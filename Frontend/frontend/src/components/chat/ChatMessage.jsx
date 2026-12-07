import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ChevronDown,
  ChevronRight,
  Search,
  FileText,
  Globe,
  Wrench,
  CheckCircle,
  AlertCircle,
  Clock,
  User,
  Bot,
  Download,
} from "lucide-react";
import { Link } from "react-router-dom";
import { apiUrl } from "../../services/api";

// ── Tool Call Card ────────────────────────────────────────────────────────────

const TOOL_ICONS = {
  search_tool: Globe,
  fetch_full_documents: FileText,
  fetch_relevant_documents: FileText,
  create_rks_document: FileText,
  prepare_rks_compose_link: FileText,
  convert_pdf_to_docx: FileText,
  generate_amendment_document: Wrench,
};

const TOOL_LABELS = {
  search_tool: "Pencarian Internet",
  fetch_full_documents: "Ambil Dokumen Lengkap",
  fetch_relevant_documents: "Ambil Dokumen Relevan",
  create_rks_document: "Buat Dokumen RKS",
  prepare_rks_compose_link: "Siapkan Form RKS",
  convert_pdf_to_docx: "Konversi ke DOCX",
  generate_amendment_document: "Buat Dokumen Amandemen",
};

function ToolCallCard({ tool }) {
  const [open, setOpen] = useState(false);
  const Icon = TOOL_ICONS[tool.name] || Wrench;
  const label = TOOL_LABELS[tool.name] || tool.name;

  const statusIcon =
    tool.status === "done" ? (
      <CheckCircle size={13} className="shrink-0 text-emerald-500 dark:text-emerald-400" />
    ) : tool.status === "error" ? (
      <AlertCircle size={13} className="shrink-0 text-red-500 dark:text-red-400" />
    ) : (
      <Clock size={13} className="shrink-0 animate-pulse text-amber-500 dark:text-amber-400" />
    );

  let inputStr = "";
  let outputStr = "";
  try {
    const inp = tool.input;
    inputStr = typeof inp === "string" ? inp : JSON.stringify(inp, null, 2);
  } catch {
    inputStr = String(tool.input ?? "");
  }
  try {
    const out = tool.output;
    outputStr = typeof out === "string" ? out : JSON.stringify(out, null, 2);
  } catch {
    outputStr = String(tool.output ?? "");
  }

  return (
    <div
      className={[
        "overflow-hidden rounded-xl border transition-colors",
        open
          ? "border-blue-200 bg-white shadow-2xs dark:border-blue-500/35 dark:bg-[#0c1a33]"
          : "border-slate-200/80 bg-white/80 hover:border-slate-300 dark:border-slate-700/70 dark:bg-[#0c1a33]/80 dark:hover:border-slate-600",
      ].join(" ")}
    >
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between gap-3 px-3.5 py-2.5 text-left text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50/80 dark:text-slate-200 dark:hover:bg-slate-800/40"
      >
        <span className="flex min-w-0 items-center gap-2">
          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-sky-300">
            <Icon size={13} />
          </span>
          <span className="truncate font-semibold text-slate-800 dark:text-slate-100">
            {label}
          </span>
          {statusIcon}
        </span>
        <span className="shrink-0 text-slate-400 dark:text-slate-500">
          {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        </span>
      </button>

      {open && (
        <div className="space-y-2.5 border-t border-slate-100 bg-slate-50/60 px-3.5 py-3 dark:border-slate-800 dark:bg-[#081224]/60">
          <div>
            <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
              <Search size={11} /> Input
            </div>
            <pre className="max-h-48 overflow-auto rounded-lg border border-slate-200/80 bg-white p-2.5 text-[11px] leading-relaxed text-slate-700 dark:border-slate-700/70 dark:bg-[#091529] dark:text-slate-300">
              {inputStr}
            </pre>
          </div>
          {outputStr && (
            <div>
              <div className="mb-1 flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                <CheckCircle size={11} /> Output
              </div>
              <pre className="max-h-56 overflow-auto rounded-lg border border-slate-200/80 bg-white p-2.5 text-[11px] leading-relaxed text-slate-700 dark:border-slate-700/70 dark:bg-[#091529] dark:text-slate-300">
                {outputStr}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ── File Download Card Component ──────────────────────────────────────────────

function FileDownloadCard({ file }) {
  const isPdf = file.type === "pdf";
  return (
    <div className="surface-card flex items-center gap-3.5 p-3.5">
      <div
        className={[
          "relative flex h-11 w-11 shrink-0 items-center justify-center rounded-xl",
          isPdf
            ? "bg-red-50 text-red-600 ring-1 ring-red-100 dark:bg-red-500/15 dark:text-red-300 dark:ring-red-500/30"
            : "bg-blue-50 text-blue-600 ring-1 ring-blue-100 dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30",
        ].join(" ")}
      >
        <FileText size={20} />
        <span
          className={[
            "absolute -bottom-1 -right-1 rounded px-1 py-0.2 text-[9px] font-bold tracking-wider text-white uppercase",
            isPdf ? "bg-red-600" : "bg-blue-600",
          ].join(" ")}
        >
          {isPdf ? "PDF" : "DOCX"}
        </span>
      </div>
      <div className="min-w-0 flex-1">
        <div
          className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100"
          title={file.name}
        >
          {file.name}
        </div>
        <div className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
          {file.label ||
            (isPdf ? "Pratinjau Dokumen PDF" : "Dokumen Resmi Microsoft Word")}
        </div>
      </div>
      <a
        href={apiUrl(file.url)}
        download={file.name}
        target="_blank"
        rel="noreferrer"
        title={`Unduh ${file.name}`}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      >
        <Download size={14} />
        <span>Unduh</span>
      </a>
    </div>
  );
}

// ── RKS Compose Link Card (navigasi internal, bukan unduhan) ──────────────────

function isRksPageUrl(url) {
  return typeof url === "string" && url.startsWith("/generate-rks");
}

function RksLinkCard({ link }) {
  return (
    <div className="surface-card flex items-center gap-3.5 p-3.5">
      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-blue-50 text-blue-600 ring-1 ring-blue-100 dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30">
        <FileText size={20} />
      </div>
      <div className="min-w-0 flex-1">
        <div
          className="truncate text-sm font-semibold text-slate-800 dark:text-slate-100"
          title={link.judul}
        >
          {link.judul || "Penyusunan RKS"}
        </div>
        <div className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
          {link.message || "Form Penyusunan RKS sudah disiapkan."}
        </div>
      </div>
      <Link
        to={link.url}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
      >
        <span>Buka Penyusunan RKS</span>
      </Link>
    </div>
  );
}

// ── Helper to extract generated files from tool calls and markdown ────────────

const DOC_GEN_TOOLS = new Set([
  "convert_pdf_to_docx",
  "create_rks_document",
  "generate_amendment_document",
]);

function extractRksLinks(tool_calls = []) {
  const links = [];
  for (const tc of tool_calls) {
    if (tc.name !== "prepare_rks_compose_link" || !tc.output || tc.status === "error") continue;
    let parsed = null;
    if (typeof tc.output === "object") {
      parsed = tc.output;
    } else if (typeof tc.output === "string") {
      try {
        parsed = JSON.parse(tc.output);
      } catch {
        parsed = null;
      }
    }
    if (parsed && parsed.status === "siap_disusun" && isRksPageUrl(parsed.rks_page_url)) {
      links.push({ url: parsed.rks_page_url, judul: parsed.judul, message: parsed.message });
    }
  }
  return links;
}

function extractDownloadableFiles(tool_calls = [], content = "") {
  const files = [];
  const seenUrls = new Set();
  let hasSuccessfulDocTool = false;

  // 1. Scan tool_calls outputs (convert_pdf_to_docx, create_rks_document, etc.)
  for (const tc of tool_calls) {
    if (!tc.output || tc.status === "error") continue;
    let parsed = null;
    if (typeof tc.output === "object") {
      parsed = tc.output;
    } else if (typeof tc.output === "string") {
      try {
        parsed = JSON.parse(tc.output);
      } catch {
        // Fallback: extract .docx filename from raw text output
        const docxMatch = tc.output.match(/([a-zA-Z0-9_\-.\s]+\.docx)/i);
        if (docxMatch) {
          const fn = docxMatch[1].trim();
          const url =
            tc.name === "generate_amendment_document"
              ? `/api/amendment/download/${encodeURIComponent(fn)}`
              : `/api/download/${encodeURIComponent(fn)}`;
          if (!seenUrls.has(url)) {
            seenUrls.add(url);
            files.push({
              name: fn,
              url,
              type: "docx",
              label:
                tc.name === "generate_amendment_document"
                  ? "Dokumen Amandemen Kontrak"
                  : "Dokumen Hasil Konversi Word",
            });
          }
          if (DOC_GEN_TOOLS.has(tc.name)) {
            hasSuccessfulDocTool = true;
          }
        }
      }
    }

    if (parsed) {
      if (parsed.status === "gagal" || parsed.status === "error" || parsed.error) {
        continue;
      }
      // Usulan belum berupa dokumen; tautan form RKS bukan unduhan.
      if (parsed.status === "perlu_konfirmasi" || parsed.status === "siap_disusun") {
        continue;
      }

      if (DOC_GEN_TOOLS.has(tc.name)) {
        hasSuccessfulDocTool = true;
      }

      const isAmendment = tc.name === "generate_amendment_document";

      if (parsed.filename) {
        const url =
          parsed.download_url &&
          (!isAmendment || parsed.download_url.includes("/api/amendment/download/"))
            ? parsed.download_url
            : isAmendment
              ? `/api/amendment/download/${encodeURIComponent(parsed.filename)}`
              : `/api/download/${encodeURIComponent(parsed.filename)}`;
        if (!seenUrls.has(url)) {
          seenUrls.add(url);
          files.push({
            name: parsed.filename,
            url,
            type: parsed.filename.toLowerCase().endsWith(".pdf") ? "pdf" : "docx",
            label:
              parsed.title ||
              (isAmendment
                ? "Dokumen Amandemen Kontrak"
                : "Dokumen Hasil Konversi Word"),
          });
        }
      } else if (parsed.artifact_id) {
        const docxUrl = `/api/rks/${parsed.artifact_id}/document.docx`;
        if (!seenUrls.has(docxUrl)) {
          seenUrls.add(docxUrl);
          files.push({
            name: `RKS-${parsed.artifact_id.slice(0, 8)}.docx`,
            url: docxUrl,
            type: "docx",
            label: "Draf Dokumen RKS Pertamina",
          });
        }
      }
    }
  }

  // 2. Scan Markdown content for links pointing to generated files
  // Only add markdown links when a document-generation/conversion tool succeeded
  // to avoid fake download cards from LLM hallucinations.
  if (hasSuccessfulDocTool) {
    const linkRegex =
      /\[([^\]]+)\]\(((\/api\/(?:download|rks|tender\/download|amendment\/download)[^\)]+)|[^\)]+\.(?:docx|pdf))\)/gi;
    let match;
    while ((match = linkRegex.exec(content)) !== null) {
      const label = match[1];
      const url = match[2];
      if (!seenUrls.has(url)) {
        seenUrls.add(url);
        const name = url.split("/").pop() || label;
        files.push({
          name,
          url,
          type: url.toLowerCase().endsWith(".pdf") ? "pdf" : "docx",
          label,
        });
      }
    }
  }

  return files;
}

// ── Typing indicator ──────────────────────────────────────────────────────────

export function TypingIndicator() {
  return (
    <div className="fade-in flex items-start gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white text-blue-600 shadow-2xs ring-1 ring-slate-200 dark:bg-slate-800 dark:text-sky-300 dark:ring-slate-700">
        <Bot className="h-4 w-4" />
      </div>
      <div className="surface-card flex items-center gap-1.5 rounded-2xl px-4 py-3.5">
        <span className="h-2 w-2 animate-bounce rounded-full bg-blue-500 [animation-delay:-0.2s]" />
        <span className="h-2 w-2 animate-bounce rounded-full bg-blue-500 [animation-delay:-0.1s]" />
        <span className="h-2 w-2 animate-bounce rounded-full bg-blue-500" />
      </div>
    </div>
  );
}

// ── Main ChatMessage ──────────────────────────────────────────────────────────

export default function ChatMessage({ message }) {
  const { role, content, tool_calls = [] } = message;

  const isHuman = role === "human";
  const isAI = role === "ai";
  const downloadableFiles = isAI
    ? extractDownloadableFiles(tool_calls, content)
    : [];
  const rksLinks = isAI ? extractRksLinks(tool_calls) : [];

  return (
    <div className={`fade-in flex items-start gap-3 ${isHuman ? "flex-row-reverse" : ""}`}>
      <div
        className={[
          "flex h-9 w-9 shrink-0 items-center justify-center rounded-full ring-1",
          isHuman
            ? "bg-blue-600 text-white ring-blue-600"
            : "bg-white text-blue-600 shadow-2xs ring-slate-200 dark:bg-slate-800 dark:text-sky-300 dark:ring-slate-700",
        ].join(" ")}
      >
        {isHuman ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>

      <div className={`min-w-0 max-w-[85%] space-y-2.5 sm:max-w-[80%] ${isHuman ? "items-end" : ""}`}>
        {/* Tool calls (shown above AI response text) */}
        {tool_calls.length > 0 && (
          <div className="space-y-2">
            {tool_calls.map((tc, i) => (
              <ToolCallCard key={i} tool={tc} />
            ))}
          </div>
        )}

        {/* Dedicated File Download Cards */}
        {downloadableFiles.length > 0 && (
          <div className="space-y-2">
            {downloadableFiles.map((file, i) => (
              <FileDownloadCard key={i} file={file} />
            ))}
          </div>
        )}

        {/* RKS compose link cards (internal navigation) */}
        {rksLinks.length > 0 && (
          <div className="space-y-2">
            {rksLinks.map((link, i) => (
              <RksLinkCard key={i} link={link} />
            ))}
          </div>
        )}

        {/* Message text */}
        {content && (
          <div
            className={[
              "rounded-2xl px-4 py-3.5",
              isHuman
                ? "bg-blue-600 text-white shadow-sm shadow-blue-600/20"
                : "surface-card text-slate-800 dark:text-slate-100",
            ].join(" ")}
          >
            {isHuman ? (
              <p className="whitespace-pre-wrap text-sm leading-relaxed">{content}</p>
            ) : (
              <div className="prose max-w-none text-sm leading-relaxed">
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    a: ({ node, href, children, ...props }) => {
                      if (isRksPageUrl(href)) {
                        return (
                          <Link
                            to={href}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 no-underline transition-colors hover:bg-blue-100 dark:bg-blue-500/15 dark:text-sky-300 dark:hover:bg-blue-500/25"
                          >
                            <span>{children}</span>
                          </Link>
                        );
                      }
                      const isDownload =
                        href &&
                        (href.startsWith("/api/") ||
                          href.match(/\.(docx|pdf)$/i));
                      if (isDownload) {
                        return (
                          <a
                            href={apiUrl(href)}
                            download
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 no-underline transition-colors hover:bg-blue-100 dark:bg-blue-500/15 dark:text-sky-300 dark:hover:bg-blue-500/25"
                            {...props}
                          >
                            <Download size={13} />
                            <span>{children}</span>
                          </a>
                        );
                      }
                      return (
                        <a
                          href={href}
                          target="_blank"
                          rel="noreferrer"
                          {...props}
                        >
                          {children}
                        </a>
                      );
                    },
                  }}
                >
                  {content}
                </ReactMarkdown>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
