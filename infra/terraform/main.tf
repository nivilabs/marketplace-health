# infra/terraform/main.tf — the whole Google Cloud setup for the backend.
# `terraform apply` builds or updates everything; `terraform destroy` tears it
# all down. Run by the Deploy / Destroy buttons in GitHub Actions — see
# .github/workflows/backend_deploy.yml and backend_destroy.yml.
#
# Mirrors calendar-ocr's infra/terraform/main.tf structure (ADR-027 in that
# repo) — one Cloud Run service, own project (no Firebase/user-identity reuse
# need here — this product has no accounts).
#
# One real architectural difference from the other products: the plan-data
# SQLite files (backend/app/data_pipeline/store.py) were on a persistent Azure
# Files mount so they survive restarts instead of re-downloading/rebuilding
# CMS's plan-attribute files every time. Cloud Run has no direct equivalent —
# the closest is a Cloud Storage FUSE volume mount (GA, gen2 execution
# environment only), which is what `google_storage_bucket.plan_data` +
# the `volumes`/`volume_mounts` blocks below provide.
#
# IMPORTANT: max_instance_count is pinned to 1 (see the backend service
# below). store.py's background-build path uses a THREADING lock, which only
# protects one process — concurrent Cloud Run instances racing to build the
# same state's SQLite file onto the same GCS-mounted path would NOT be safe.
# This is a deliberate scale ceiling, not an oversight — raise it only after
# adding real cross-instance build coordination (e.g. a Cloud Storage lock
# object, or moving the build step out of the request path entirely).
#
# Not managed here (on purpose):
#   - GitHub's sign-in to Google + the state bucket: infra/bootstrap.sh (once)
#   - the CMS API key's value: Terraform only wires it into the container, so
#     destroy never deletes it
#   - the plan-data bucket's CONTENTS: destroy removes the bucket itself
#     (nothing sensitive in it, just derived/rebuildable CMS data), but never
#     the secret or any other project's resources

terraform {
  required_version = ">= 1.6"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }
  backend "gcs" {
    bucket = "nivilabs-planfinder-tfstate"
    prefix = "planfinder"
  }
}

# ── Inputs ───────────────────────────────────────────────────────────────────

variable "project_id" {
  type    = string
  default = "nivilabs-planfinder"
}

variable "region" {
  type    = string
  default = "us-central1"
}

variable "image_tag" {
  type        = string
  description = "Tag of the image the workflow just pushed"
}

variable "server_version" {
  type    = string
  default = ""
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals {
  apis = toset([
    "run.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "iam.googleapis.com",
    "storage.googleapis.com",
  ])

  registry = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

# ── APIs ─────────────────────────────────────────────────────────────────────

resource "google_project_service" "apis" {
  for_each            = local.apis
  service             = each.value
  disable_on_destroy  = false
}

# ── Image storage ────────────────────────────────────────────────────────────

resource "google_artifact_registry_repository" "images" {
  location      = var.region
  repository_id = "planfinder"
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}

# ── Plan-data persistence (replaces the Azure Files mount) ──────────────────
# Derived/rebuildable data (CMS public-use files, parsed into SQLite) — not a
# backup target, just avoids re-downloading/re-parsing on every Cloud Run
# cold start. Lifecycle rule is generous since the data is small and cheap to
# keep; nothing here is secret or personal (see CLAUDE.md).

resource "google_storage_bucket" "plan_data" {
  name                        = "${var.project_id}-plan-data"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true   # derived data — safe to wipe on destroy
  depends_on                  = [google_project_service.apis]
}

# ── The account the backend runs as ──────────────────────────────────────────

resource "google_service_account" "runtime" {
  account_id   = "planfinder-api"
  display_name = "Plan Finder backend (Cloud Run)"
  depends_on   = [google_project_service.apis]
}

resource "google_project_iam_member" "runtime_secrets" {
  project = var.project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = "serviceAccount:${google_service_account.runtime.email}"
}

resource "google_storage_bucket_iam_member" "runtime_plan_data" {
  bucket = google_storage_bucket.plan_data.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.runtime.email}"
}

# ── Backend ──────────────────────────────────────────────────────────────────

resource "google_cloud_run_v2_service" "backend" {
  name                = "planfinder-api"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account       = google_service_account.runtime.email
    execution_environment = "EXECUTION_ENVIRONMENT_GEN2"
    timeout               = "60s"
    scaling {
      min_instance_count = 0
      # Pinned to 1 — see the file-level comment on why this isn't safe to
      # raise without adding cross-instance build coordination first.
      max_instance_count = 1
    }
    containers {
      image = "${local.registry}/planfinder-api:${var.image_tag}"
      ports {
        container_port = 8000
      }
      resources {
        limits = { cpu = "1", memory = "1Gi" }
      }
      env {
        name  = "PLAN_DB_DIR"
        value = "/data"
      }
      env {
        name  = "SECRETS_PROJECT"
        value = var.project_id
      }
      env {
        name  = "SERVER_VERSION"
        value = var.server_version
      }
      env {
        # Plain string naming WHICH secret to look up — the app calls Secret
        # Manager directly at runtime via its own service account (see
        # backend/app/cms/secrets.py), not Cloud Run's env-var injection, so
        # this is just an identifier, not the secret's value.
        name  = "CMS_API_KEY_SECRET"
        value = "planfinder-cms-api-key"
      }
      volume_mounts {
        name       = "plan-data"
        mount_path = "/data"
      }
    }
    volumes {
      name = "plan-data"
      gcs {
        bucket    = google_storage_bucket.plan_data.name
        read_only = false
      }
    }
  }

  depends_on = [
    google_project_iam_member.runtime_secrets,
    google_storage_bucket_iam_member.runtime_plan_data,
  ]
}

# ── Public access (app does its own rate limiting, no auth — see CLAUDE.md) ──

resource "google_cloud_run_v2_service_iam_member" "public" {
  location = var.region
  name     = google_cloud_run_v2_service.backend.name
  role     = "roles/run.invoker"
  member   = "allUsers"
}

output "backend_url" {
  value = google_cloud_run_v2_service.backend.uri
}
