# Content Staging Directory (4-Stage Gate — Stage 1: Curate)

Curators and automated ingestion scripts submit draft YAML batches, WebP thumbnails (`<= 40 KB`, EXIF-stripped), and attribution metadata **here** first — never directly to `data/offline_pack/` or training shards.

- **Ignored by runtime & `load_content_dir()`:** Only accepted, top-level `data/content/*.yaml` files are served to travelers.
- **Promotion checklist (Stage 3: Accept):**
  1. Pass automated CI validation (`content/validate.py`).
  2. Human reviewer confirms `verified_at`, `expires_at`, `source_urls`, and promotes `verification_status` off `needs_field_check` when verified.
  3. Move accepted records into `data/content/*.yaml`.
