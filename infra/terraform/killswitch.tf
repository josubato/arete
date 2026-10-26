# Wylacznik awaryjny: budzet calej puli kredytow -> Pub/Sub -> funkcja, ktora
# przy 98% odpina billing od projektu (wszystko, co kosztuje, staje).
# Sam budzet zaklada infra/scripts/budgets.sh (CI nie ma uprawnien do billingu).
# Koszt: zero (darmowe limity Cloud Run functions i Pub/Sub).

resource "google_pubsub_topic" "budget" {
  name = "arete-budget"
}

# konto, z ktorego system budzetow publikuje komunikaty
resource "google_pubsub_topic_iam_member" "budget_publisher" {
  topic  = google_pubsub_topic.budget.id
  role   = "roles/pubsub.publisher"
  member = "serviceAccount:billing-budget-alert@system.gserviceaccount.com"
}

resource "google_service_account" "killswitch" {
  account_id   = "arete-killswitch"
  display_name = "Arete wylacznik kosztow"
}

resource "google_project_iam_member" "killswitch" {
  for_each = toset([
    "roles/billing.projectManager", # odpiecie konta rozliczeniowego
    "roles/browser",                # odczyt stanu billingu (resourcemanager.projects.get)
    "roles/run.invoker",            # wyzwalacz Pub/Sub wola funkcje tym kontem
    "roles/logging.logWriter",
  ])
  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.killswitch.email}"
}

# budowanie funkcji (Cloud Build) na osobnym koncie zamiast domyslnego
resource "google_service_account" "build" {
  account_id   = "arete-build"
  display_name = "Arete Cloud Build (funkcje)"
}

resource "google_project_iam_member" "build" {
  for_each = toset([
    "roles/cloudbuild.builds.builder",
    "roles/logging.logWriter",
    "roles/artifactregistry.writer",
    "roles/storage.objectViewer",
  ])
  project = var.project_id
  role    = each.key
  member  = "serviceAccount:${google_service_account.build.email}"
}

resource "google_storage_bucket" "functions" {
  name                        = "${var.project_id}-arete-functions"
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
}

data "archive_file" "killswitch" {
  type        = "zip"
  source_dir  = "${path.module}/../functions/killswitch"
  output_path = "${path.module}/.build/killswitch.zip"
  # te same uprawnienia plikow w zipie na kazdym komputerze - inaczej zip
  # z laptopa i z CI ma inny skrot i kazdy apply wgrywa funkcje od nowa
  output_file_mode = "0644"
}

resource "google_storage_bucket_object" "killswitch" {
  name   = "killswitch-${data.archive_file.killswitch.output_md5}.zip"
  bucket = google_storage_bucket.functions.name
  source = data.archive_file.killswitch.output_path
}

resource "google_cloudfunctions2_function" "killswitch" {
  name     = "arete-killswitch"
  location = var.region

  build_config {
    runtime         = "python312"
    entry_point     = "kill"
    service_account = google_service_account.build.id
    source {
      storage_source {
        bucket = google_storage_bucket.functions.name
        object = google_storage_bucket_object.killswitch.name
      }
    }
  }

  service_config {
    max_instance_count    = 1
    available_memory      = "256M"
    timeout_seconds       = 60
    ingress_settings      = "ALLOW_INTERNAL_ONLY"
    service_account_email = google_service_account.killswitch.email
    environment_variables = {
      PROJECT_ID  = var.project_id
      BUDGET_NAME = "arete-kredyty"
      THRESHOLD   = "0.98"
      DRY_RUN     = "true" # po tescie na sucho przelaczyc na "false"
    }
  }

  event_trigger {
    trigger_region        = var.region
    event_type            = "google.cloud.pubsub.topic.v1.messagePublished"
    pubsub_topic          = google_pubsub_topic.budget.id
    retry_policy          = "RETRY_POLICY_DO_NOT_RETRY" # budzet i tak wysyla komunikaty co kilka godzin
    service_account_email = google_service_account.killswitch.email
  }

  depends_on = [google_project_iam_member.build, google_project_iam_member.killswitch]
}
