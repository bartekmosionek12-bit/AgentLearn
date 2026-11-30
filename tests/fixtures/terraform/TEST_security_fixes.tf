# AgentLearn: propozycje IAM do przegladu; niczego nie wdrazamy.
# Dodanie uprawnienia nie usuwa szerokiej roli. Najpierw sprawdz plan.

resource "google_storage_bucket_iam_member" "am_grant_fdde8cb60580fdd1" {
  bucket = google_storage_bucket.am_data.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.am_agent.email}"
}

resource "google_cloud_run_v2_service_iam_member" "am_grant_5be6ea2cf698b770" {
  project  = google_cloud_run_v2_service.am_agent.project
  location = google_cloud_run_v2_service.am_agent.location
  name     = google_cloud_run_v2_service.am_agent.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.am_agent.email}"
}
