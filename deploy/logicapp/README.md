# Penjadwal jam kerja backend (Azure Logic Apps)

Dua Logic App (Consumption, `indonesiacentral`, resource group `pertamina-chatbot-rg`) mengatur
`minReplicas` Container App `pertamina-backend`, Senin-Jumat, zona waktu `SE Asia Standard Time` (WIB):

| Logic App | Jam | Target minReplicas |
|---|---|---|
| `pertamina-backend-nyala` | 06:50 | 1 |
| `pertamina-backend-mati` | 19:00 | 0 |

Alur: GET Container App, bila minReplicas sudah sama dengan target selesai tanpa perubahan, bila beda
PATCH hanya `properties.template` (scale.minReplicas diganti). `configuration` (secret) tidak pernah dikirim.
Autentikasi memakai system-assigned managed identity dengan role Contributor pada Container App saja.

## Deploy (Git Bash; di Windows pakai MSYS_NO_PATHCONV=1)

```bash
RG=pertamina-chatbot-rg
for n in nyala mati; do
  az deployment group create -g $RG -n logic-$n -f deploy/logicapp/jam-kerja.json \
    -p @deploy/logicapp/$n.parameters.json -p location=indonesiacentral
done
APP=$(az containerapp show -n pertamina-backend -g $RG --query id -o tsv)
for n in nyala mati; do
  P=$(az deployment group show -g $RG -n logic-$n --query properties.outputs.principalId.value -o tsv)
  az role assignment create --role Contributor --assignee-object-id $P \
    --assignee-principal-type ServicePrincipal --scope "$APP"
done
```

Provider harus terdaftar sekali: `az provider register -n Microsoft.Logic --wait`.
Tunggu beberapa menit setelah role assignment sebelum run pertama.

## Uji manual

```bash
B=/subscriptions/<sub>/resourceGroups/pertamina-chatbot-rg/providers/Microsoft.Logic/workflows
az rest --method post --url "$B/pertamina-backend-nyala/triggers/Recurrence/run?api-version=2016-06-01"
az rest --method get  --url "$B/pertamina-backend-nyala/runs?api-version=2016-06-01&\$top=1"
```

Catatan: perubahan minReplicas membuat revisi baru dan me-restart container.

## Nonaktifkan / hapus

```bash
az rest --method post --url "$B/pertamina-backend-nyala/disable?api-version=2016-06-01"   # enable untuk mengaktifkan lagi
az resource delete --ids "$B/pertamina-backend-nyala"
```
