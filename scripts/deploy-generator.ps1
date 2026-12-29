$root = Split-Path $PSScriptRoot -Parent
$app  = "$root\services\file-generator"
$tf   = "$root\infra\file_generator.tf"

Push-Location $app
python -m pytest -q
$tests = $LASTEXITCODE
Pop-Location
if ($tests -ne 0) { throw "Tests failed" }

# The generator must be able to check whether a file already exists.
$iam = "$root\infra\iam.tf"
$text = Get-Content $iam -Raw
$text -replace '(?s)("file_generator_landing"[^}]*?)objectCreator', '$1objectUser' | Set-Content $iam -NoNewline

$tag = Get-Date -Format "yyyyMMdd-HHmmss"
gcloud.cmd builds submit $app --tag "asia-south1-docker.pkg.dev/pavan-gcp-ecommerce-assignment/ecommerce-apps/file-generator:$tag"
if ($LASTEXITCODE -ne 0) { throw "Build failed" }
(Get-Content $tf) -replace '/file-generator:[^"]+', "/file-generator:$tag" | Set-Content $tf

# Bring a job that was created by hand under Terraform.
gcloud.cmd run jobs describe file-generator --region=asia-south1 --format="value(metadata.name)" 2>$null
$exists = $LASTEXITCODE -eq 0
$managed = terraform "-chdir=$root\infra" state list | Select-String "google_cloud_run_v2_job.file_generator$"
if ($exists -and -not $managed) {
    terraform "-chdir=$root\infra" import google_cloud_run_v2_job.file_generator projects/pavan-gcp-ecommerce-assignment/locations/asia-south1/jobs/file-generator
    if ($LASTEXITCODE -ne 0) { throw "Import failed" }
}

terraform "-chdir=$root\infra" apply
if ($LASTEXITCODE -ne 0) { throw "Terraform failed" }

# First load: items and FX for 32 days, so that they join to the extracted orders.
gcloud.cmd run jobs execute file-generator --region=asia-south1 "--update-env-vars=DATA_DATE=2026-12-02,BACKFILL_DAYS=32,FORCE_PRODUCTS=true" --wait
if ($LASTEXITCODE -ne 0) { throw "Job failed" }
gcloud.cmd storage ls "gs://pavan-gcp-ecommerce-assignment-landing/**" | Set-Content "$root\docs\evidence\05-landing-files.txt"
Write-Host "Done. Files listed in docs\evidence\05-landing-files.txt"
