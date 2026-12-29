$root = Split-Path $PSScriptRoot -Parent
$app  = "$root\services\orders-extractor"
if (Select-String -Path "$app\main.py","$app\extractor\api_client.py" -Pattern "pagination|next_page_number") {
    throw "OLD CODE in local files"
}
$tag   = Get-Date -Format "yyyyMMdd-HHmmss"
$image = "asia-south1-docker.pkg.dev/pavan-gcp-ecommerce-assignment/ecommerce-apps/orders-extractor:$tag"
gcloud.cmd builds submit $app --tag $image
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
$tf = "$root\infra\cloud_run_jobs.tf"
(Get-Content $tf) -replace 'orders-extractor:[^"]+', "orders-extractor:$tag" | Set-Content $tf
terraform "-chdir=$root\infra" apply
if ($LASTEXITCODE -ne 0) { throw "Terraform failed" }
gcloud.cmd run jobs execute orders-extractor --region=asia-south1 --update-env-vars=AIRFLOW_LOGICAL_DATE=2026-12-01 --wait
if ($LASTEXITCODE -ne 0) { throw "Job failed" }
