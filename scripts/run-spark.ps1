param([string]$Start = "2026-12-01", [string]$End = "2026-12-02")

$root    = Split-Path $PSScriptRoot -Parent
$project = "pavan-gcp-ecommerce-assignment"
$region  = "asia-south1"

# Create the tokenization key once. It is never written to disk.
$version = gcloud.cmd secrets versions list pii-tokenization-key --filter=state=enabled --format="value(name)"
if (-not $version) {
    python -c "import secrets,sys; sys.stdout.write(secrets.token_hex(32))" |
        gcloud.cmd secrets versions add pii-tokenization-key --data-file=-
    if ($LASTEXITCODE -ne 0) { throw "Could not create the key" }
}

# Dataproc Serverless needs Private Google Access on its subnet.
gcloud.cmd compute networks subnets update default --region=$region --enable-private-ip-google-access
if ($LASTEXITCODE -ne 0) { throw "Subnet update failed" }

terraform "-chdir=$root\infra" apply
if ($LASTEXITCODE -ne 0) { throw "Terraform failed" }

$runId = Get-Date -Format "yyyyMMdd-HHmmss"
gcloud.cmd dataproc batches submit pyspark "$root\spark\job.py" `
    --batch="processing-$runId" --region=$region --version=2.2 --subnet=default `
    --py-files="$root\spark\transforms.py" `
    --deps-bucket="gs://$project-processed" `
    --service-account="spark-processor@$project.iam.gserviceaccount.com" `
    --properties="spark.driver.cores=4,spark.executor.cores=4,spark.executor.instances=2,spark.dynamicAllocation.enabled=false" `
    -- --project=$project --raw="$project-raw" --landing="$project-landing" `
       --processed="$project-processed" --start=$Start --end=$End --run-id=$runId
if ($LASTEXITCODE -ne 0) { throw "Spark batch failed" }