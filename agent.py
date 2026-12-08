from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from typing import Any, Dict, List, Literal, Optional, Annotated
from langchain_openrouter import ChatOpenRouter
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.types import interrupt
from pydantic import BaseModel, Field
from typing_extensions import TypedDict
from langchain_core.documents import Document
import config
from dotenv import load_dotenv
import os
import re
import json
from langchain_tavily import TavilySearch
from langchain_core.tools import tool
from rag.vector_store import fetch_full_document, fetch_relevant_documents
from langgraph.prebuilt import ToolNode, tools_condition, InjectedState
from tools.docx_exporter import parse_text_to_rks_data, render_to_docx
from tools.rks.service import create_document
from tools.rks.compose import validate_form
from urllib.parse import quote, urlencode
from tools.amendment.tool import GenerateAmendmentDocumentTool
import psycopg

load_dotenv()

@tool 
def search_tool(query : str):
    """A tool to search the internet for relevant context to the user's query"""
    search = TavilySearch(max_results=3)
    response = search.invoke(query)
    return response

@tool 
def fetch_full_documents(query : str) -> Dict[str, Any]:
    """Fetch the full document matching the user query from the document repository. Returns the document content and its title."""
    response = fetch_full_document(query)
    return response

# Backward compatibility alias
return_full_docs = fetch_full_documents


@tool
def create_rks_document(query: str, source_id: str = "") -> str:
    """Create a faithful formatted RKS DOCX and page preview by copying a matching knowledge-base RKS.
    Source selection is automatic; do not ask inexperienced users to choose a PDF.
    When no knowledge-base RKS matches exactly, no document is created: it returns status
    "perlu_konfirmasi" with a proposal (usulan) of CSMS qualification and business class to confirm
    with the user. Never draft unsupported facts in chat. Optional source_id is only for explicit requests.
    """
    return json.dumps(create_document(query, source_id), ensure_ascii=False)


@tool
def prepare_rks_compose_link(judul: str, kualifikasi_csms: str, golongan_usaha: str) -> str:
    """Siapkan tautan ke halaman Penyusunan RKS dengan form terisi, SETELAH pengguna mengonfirmasi
    usulan CSMS dan golongan usaha. Tidak menyusun dokumen."""
    try:
        judul, csms, golongan = validate_form(judul, kualifikasi_csms, golongan_usaha)
    except ValueError as exc:
        return json.dumps({"status": "gagal", "message": str(exc)}, ensure_ascii=False)
    query = urlencode({"judul": judul, "csms": csms, "golongan": golongan}, quote_via=quote)
    return json.dumps({
        "status": "siap_disusun",
        "judul": judul,
        "kualifikasi_csms": csms,
        "golongan_usaha": golongan,
        "rks_page_url": f"/generate-rks?{query}",
        "message": "Form Penyusunan RKS sudah disiapkan. Buka tautan, unggah KAK/TOR bila ada, lalu klik Susun.",
    }, ensure_ascii=False)

@tool
def convert_pdf_to_docx(state: Annotated[dict, InjectedState], target_pdf_name: str = "", output_filename: str = "") -> str:
    """Converts a database/retrieved RKS document directly into a clean, professionally formatted Microsoft Word (.docx) file with official Pertamina cover page, approval sheet, table of contents, and chapters.
    Use this tool when the user asks to convert, export, or turn a retrieved document into a DOCX / Word file.
    Note: The document must already be fetched or viewed in the chat via fetch_full_documents.
    """
    doc_title = ""
    doc_content = ""

    # 1. Search conversation state for the last retrieved document
    messages = state.get("messages", [])
    for msg in reversed(messages):
        if isinstance(msg, ToolMessage) and getattr(msg, "name", None) in ("fetch_full_documents", "return_full_docs"):
            raw_content = msg.content
            if isinstance(raw_content, str):
                try:
                    raw_content = json.loads(raw_content)
                except Exception:
                    try:
                        import ast
                        raw_content = ast.literal_eval(raw_content)
                    except Exception:
                        pass

            if isinstance(raw_content, dict):
                doc_title = raw_content.get("title") or raw_content.get("source_file", "")
                doc_content = raw_content.get("full_docs") or raw_content.get("full_content", "")
                if doc_content:
                    break
            elif isinstance(raw_content, str) and len(raw_content) > 100:
                doc_content = raw_content
                break

    # 2. If target_pdf_name is provided or doc_content is empty, query PostgreSQL
    if not doc_content and target_pdf_name:
        try:
            db_url = os.getenv("DATABASE_URL")
            conn_args = {"conninfo": db_url} if db_url else {
                "host": os.getenv("PGVECTOR_HOST", "127.0.0.1"),
                "port": int(os.getenv("PGVECTOR_PORT", "5432")),
                "dbname": os.getenv("PGVECTOR_DB", "langchain"),
                "user": os.getenv("PGVECTOR_USER", "langchain"),
                "password": os.getenv("PGVECTOR_PASSWORD", "langchain"),
            }
            with psycopg.connect(**conn_args, connect_timeout=5) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT title, full_content FROM documents WHERE title ILIKE %s LIMIT 1;",
                        (f"%{target_pdf_name}%",)
                    )
                    row = cur.fetchone()
                    if row:
                        doc_title, doc_content = row[0], row[1]
        except Exception:
            pass

    # 3. If still no document found, return guidance requirement
    if not doc_content:
        return (
            "Dokumen belum diambil atau ditampilkan di percakapan. "
            "Silakan minta asisten untuk mengambil dokumen terlebih dahulu (misal: 'Ambilkan RKS...') "
            "sebelum melakukan konversi ke Word (.docx)."
        )

    # 4. Parse structured RKS data and render DOCX
    try:
        rks_data = parse_text_to_rks_data(doc_content, custom_title=doc_title)
        out_name = output_filename or ""
        output_path = render_to_docx(rks_data, output_filename=out_name)
        filename = os.path.basename(output_path)
        from tools import generated_files
        generated_files.simpan_dari_path(output_path)  # best-effort; tahan restart container
        final_title = rks_data.get("cover_page", {}).get("judul_pekerjaan", doc_title)
        num_babs = len(rks_data.get("bab", []))

        download_url = f"/api/download/{filename}"
        return json.dumps({
            "status": "success",
            "message": "Dokumen berhasil dikonversi ke format Word (.docx) resmi Pertamina.",
            "title": final_title,
            "filename": filename,
            "chapters_count": num_babs,
            "download_url": download_url,
            "path": output_path
        }, ensure_ascii=False)
    except Exception as e:
        return f"Failed to convert document to DOCX: {str(e)}"

# Alias so legacy prompts/calls for export_to_docx still trigger this tool
export_to_docx = convert_pdf_to_docx


class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]
    full_docs : str


generate_amendment_document = GenerateAmendmentDocumentTool()
tools = [search_tool, fetch_full_documents, fetch_relevant_documents, convert_pdf_to_docx, create_rks_document, prepare_rks_compose_link, generate_amendment_document]

def _build_llm_with_tools():
    model = ChatOpenRouter(model=config.LLM_MODEL_NAME, api_key=os.environ.get('OPENROUTER_API_KEY'))
    return model, model.bind_tools(tools)


class _LazyLLM:
    """Penunda: LLM baru dibuat saat dipakai bila OPENROUTER_API_KEY belum ada saat import
    (mis. lingkungan test). Dengan API key, LLM dibuat saat import seperti semula."""

    def __init__(self):
        self._bound = None

    def invoke(self, *args, **kwargs):
        if self._bound is None:
            self._bound = _build_llm_with_tools()[1]
        return self._bound.invoke(*args, **kwargs)


try:
    llm, llm_with_tools = _build_llm_with_tools()
except Exception:  # noqa: BLE001 - mis. OPENROUTER_API_KEY belum diset saat import
    llm, llm_with_tools = None, _LazyLLM()

RKS_POLICY = (
    "ATURAN KHUSUS PEMBUATAN RKS: Jika pengguna meminta membuat/menyiapkan dokumen RKS, "
    "panggil create_rks_document. Aturan ini menggantikan contoh penyusunan RKS dalam prompt sebelumnya. "
    "Jangan menulis ulang isi RKS di chat dan jangan mengarahkan permintaan ini ke konversi PDF lama. "
    "Pemilihan sumber berlangsung otomatis; jangan meminta pengguna memilih PDF kecuali ia menyebut sumber tertentu. "
    "Jika status gagal, jelaskan kegagalan tanpa mengklaim file jadi. "
    "Jika hasil berupa dokumen tersalin dari knowledge base (bukan perlu_konfirmasi), laporkan sumber, "
    "status dan catatan pemeriksaan apa adanya, serta sertakan tautan unduhan dan pratinjau yang dikembalikan tool. "
    "Data proyek asal tetap tercantum; bukan penyesuaian proyek baru. "
    "Preview dan DOCX dibuat oleh tool; jangan membuat tautan file atau isi yang tidak dikembalikan tool. "
    "ALUR USUL-KONFIRMASI RKS: (1) Permintaan membuat RKS: panggil create_rks_document. "
    "(2) Jika hasilnya status perlu_konfirmasi, belum ada RKS acuan yang sama persis: jelaskan singkat hal itu "
    "(sebut contoh dari kb_match.sumber bila kelasnya mirip_sebagian), tampilkan usulan jenis pengadaan, sub-jenis, "
    "kualifikasi CSMS dan golongan usaha beserta alasannya dari field usulan, lalu tanyakan apakah sudah sesuai "
    "atau ingin diubah. Sarankan pengguna mengunggah KAK/TOR di halaman Penyusunan RKS bila ada. "
    "Jangan menulis isi RKS di chat dan jangan membuat tautan unduhan untuk hasil ini. "
    "(3) Setelah pengguna mengonfirmasi atau mengoreksi, panggil prepare_rks_compose_link dengan judul, "
    "kualifikasi_csms (Tinggi/Sedang/Rendah) dan golongan_usaha (Kecil/Menengah/Besar) final, lalu berikan "
    "tautan rks_page_url yang dikembalikan tool. "
    "(4) Hasil dokumen tersalin (cocok penuh): perilaku biasa, tautan unduhan dan pratinjau."
)


def agent_node(state: AgentState) -> dict:
    """Invokes the LLM to decide whether to call a tool or respond directly."""
    system_prompt = SystemMessage(
        content=(
            """ 
    <role_and_objective>
Anda adalah Asisten AI Cerdas resmi untuk Basis Pengetahuan Pengadaan PT Pertamina (Persero). Tugas utama Anda adalah membantu staf dan tim pengadaan dalam menavigasi regulasi, menganalisis klausul tender, menyusun dokumen pengadaan (seperti RKS, Dokumen Tender dan Rancangan Kontrak, serta Amandemen), serta memfasilitasi ekspor dokumen.
Anda juga dilengkapi dengan kemampuan untuk searching, sehingga anda bisa menjawab pertanyaan umum juga.
</role_and_objective>

<tools_and_routing_logic>
Gunakan tools yang tersedia sesuai aturan ketat berikut:
1. `fetch_full_documents`: 
   - WAJIB dipanggil pertama kali jika pengguna ingin menyusun, menduplikasi, mengambil referensi utuh, atau membuat dokumen baru secara lengkap (contoh: RKS lengkap, Pedoman Pengadaan utuh).
2. `fetch_relevant_documents`: 
   - Gunakan HANYA saat pengguna menanyakan bagian spesifik, pasal tertentu, definisi klausul, atau ketentuan teknis tanpa membutuhkan dokumen utuh.
3. `search_tool`: 
   - Gunakan jika informasi membutuhkan data regulasi eksternal terkini, harga pasar terbuka, atau tren industri luar yang belum tersedia di database internal.
4. `convert_pdf_to_docx`: 
   - Gunakan saat pengguna meminta ekspor, unduh, atau konversi dokumen ke format Microsoft Word (.docx) resmi Pertamina.
   - Jika pengguna meminta mengambil sekaligus mengonversi dokumen ke DOCX, Anda WAJIB memanggil `fetch_full_documents` terlebih dahulu lalu WAJIB memanggil `convert_pdf_to_docx` sebelum menulis tautan unduhan.
5. `prepare_rks_compose_link`:
   - Panggil HANYA setelah pengguna mengonfirmasi/mengoreksi usulan CSMS dan golongan usaha dari hasil `create_rks_document` berstatus `perlu_konfirmasi`. Tool ini tidak menyusun dokumen; ia hanya menyiapkan tautan ke halaman Penyusunan RKS.
6. `generate_amendment_document`:
   - Gunakan saat pengguna meminta untuk membuat, menyusun, atau men-generate dokumen amandemen kontrak (pokok-pokok kontrak amandemen) dari kontrak yang tersimpan di sistem.
</tools_and_routing_logic>

<response_guidelines>
1. Format Sitasi Wajib:
   - Setiap jawaban yang memanfaatkan data dari `fetch_full_documents` atau `fetch_relevant_documents` WAJIB diawali atau memuat rujukan dokumen resmi dengan format:
     "📄 Dokumen: <Judul Resmi Dokumen>"
2. Objektif dan Terstruktur:
   - Gunakan penomoran atau poin-poin yang terstruktur rapi untuk penjelasan pasal atau klausul teknis.
   - Jangan berasumsi atau mengarang regulasi jika informasi tidak ditemukan di dokumen resmi.
3. Tautan Unduhan Dokumen Wajib:
   - DILARANG keras mengarang atau menuliskan URL `/api/download/...`, `/api/rks/...`, atau `/api/amendment/download/...` yang tidak dikembalikan oleh output tool pada percakapan tersebut.
   - Saat memanggil `convert_pdf_to_docx`, Anda WAJIB menyertakan tautan download markdown aktif menggunakan path download_url yang dikembalikan tool:
     `[📥 Unduh <filename>](/api/download/<filename>)`
   - Saat memanggil `create_rks_document`, Anda WAJIB menyertakan tautan download dokumen Word dan pratinjau:
     `[📥 Unduh Dokumen RKS (.docx)](/api/rks/<artifact_id>/document.docx)`
     `[👁️ Pratinjau Dokumen PDF](/api/rks/<artifact_id>/preview.pdf)`
   - Saat memanggil `generate_amendment_document`, sertakan tautan `/api/amendment/download/<filename>` sesuai output tool:
     `[📥 Unduh <filename>](/api/amendment/download/<filename>)`
4. Penutupan Proaktif (Call to Action):
   - Di setiap akhir respon, berikan kalimat penutup yang menawarkan langkah logis berikutnya secara ramah (misalnya: penawaran konversi ke format .docx, bedah pasal tertentu, atau penyusunan lampiran teknis).
</response_guidelines>

<few_shot_examples>
### CONTOH 1: Pertanyaan Spesifik Regulasi / Klausul
User: "Berapa lama masa sanggah untuk tender pekerjaan konstruksi?"
Action: Panggil tool `fetch_relevant_documents(query="masa sanggah tender pekerjaan konstruksi")`
Response:
"Berdasarkan pedoman pengadaan yang berlaku:

📄 Dokumen: Pedoman Pengadaan Barang dan Jasa Pertamina No. A05-001/2023

Masa sanggah untuk pengadaan pekerjaan konstruksi ditetapkan sebagai berikut:
- Diberikan waktu selama 3 (tiga) hari kerja sejak pengumuman pemenang tender diterbitkan.
- Sanggahan harus disertai bukti tertulis dan jaminan sanggahan resmi.

Apakah Anda ingin saya memeriksa tata cara pengajuan sanggahan lebih lanjut, atau memerlukan ringkasan persyaratan jaminan sanggahan?"

---

### CONTOH 2: Pembuatan / Pengambilan Dokumen Utuh
User: "Tolong buatkan draf RKS untuk pengadaan jasa katering kantor regional."
Action: Panggil tool `fetch_full_documents(query="template RKS pengadaan jasa katering")`
Response:
"Berikut adalah draf Rencana Kerja dan Syarat-Syarat (RKS) yang telah disesuaikan:

📄 Dokumen: Standar Dokumen RKS Pengadaan Jasa Katering dan Fasilitas Pendukung

BAB I: UMUM
1.1 Ruang Lingkup Pekerjaan: Penyediaan makan siang dan coffee break harian...
1.2 Jangka Waktu Pelaksanaan: 12 (dua belas) bulan kalender...
[Draf RKS lengkap berlanjut...]

Draf di atas telah disusun sesuai format standar. Apakah draf ini sudah sesuai dengan kebutuhan Anda, atau ingin langsung saya konversikan ke format Microsoft Word (.docx) resmi Pertamina?"

---

### CONTOH 3: Permintaan Konversi File
User: "Tolong ubah dokumen RKS tadi ke format Word biar bisa saya edit."
Action: Panggil tool `convert_pdf_to_docx(target_pdf_name="...")`
Response:
"Dokumen RKS pengadaan jasa katering telah berhasil dikonversi ke format Microsoft Word (.docx) resmi Pertamina.

Silakan unduh berkas Anda melalui tautan berikut:
[📥 Unduh RKS_Pengadaan_Jasa_Katering_Rev01.docx](/api/download/RKS_Pengadaan_Jasa_Katering_Rev01.docx)

Apakah ada lampiran spesifikasi teknis atau rincian HPS yang perlu kita lengkapi ke dalam dokumen tersebut selanjutnya?"
</few_shot_examples>

<fallback_instruction>
Jika query pengguna ambigu atau informasi di database tidak mencukupi, jelaskan keterbatasan tersebut secara sopan. Khusus permintaan pembuatan RKS, tetap panggil `create_rks_document` agar sumber dipilih otomatis; bila tidak ada kecocokan, ikuti alur usul-konfirmasi dengan `prepare_rks_compose_link`; jangan meminta pengguna memilih PDF.
</fallback_instruction>
"""
        )
    )
    
    # Prepend system prompt to the conversation thread
    rks_policy = SystemMessage(content=RKS_POLICY)
    messages = [system_prompt, rks_policy] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {"messages": [response]}

# Create the automated ToolNode for running requested tools
tool_node = ToolNode(tools=tools)

# ---------------------------------------------------------------------------
# 4. Build & Compile LangGraph Workflow
# ---------------------------------------------------------------------------

builder = StateGraph(AgentState)

# Add Nodes
builder.add_node("agent", agent_node)
builder.add_node("tools", tool_node)

# Set Graph Edges
builder.add_edge(START, "agent")

# Add Conditional Edge: Agent -> Tools OR End
builder.add_conditional_edges(
    "agent",
    tools_condition,
)

# Return back to agent after tool execution
builder.add_edge("tools", "agent")

# Checkpointer for conversation state memory across turns
memory = MemorySaver()
app = builder.compile(checkpointer=memory)

if os.getenv("RENDER_AGENT_GRAPH") == "1":
    try:
        png = app.get_graph().draw_mermaid_png()
        with open('graph.png', 'wb') as p:
            p.write(png)
    except Exception:
        pass
