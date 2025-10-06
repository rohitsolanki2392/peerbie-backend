import re
import requests
import json
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.contrib.auth.models import User
from django.conf import settings

from networks.models import Network
from posts.models import Post, PostAttachment, Category
from uploads.models import Upload

def extract_data_from_string(input_string):
    """
    Extracts a 32-char hex string (session ID) from XML.
    """
    match = re.search(r'>([0-9a-fA-F]{32})<', input_string)
    return match.group(1) if match else None


class Command(BaseCommand):
    help = "Fetches and populates veterinary adoption data from BELNET API"

    def get_value(self, column_name, data):
        """
        Returns the value from the data['Cells'] list that matches the given column_name.
        """
        try:
            return [cell for cell in data['Cells'] if cell['ColumnName'] == column_name][0]['Value']
        except (IndexError, KeyError):
            return None

    def handle(self, *args, **options):
        """
        Main logic for fetching and populating data.
        """
        # Step 1: Authenticate or get session ID if required
        login_url = (
            f"https://keos.bcekmece.bel.tr/BELNET/LogonService.asmx/Login?"
            f"username={settings.BC_USERNAME}&password={settings.BC_PASSWORD}"
        )
        resp = requests.get(login_url)
        resp.raise_for_status()
        session_id = extract_data_from_string(resp.text)

        if not session_id:
            self.stderr.write("Failed to obtain session ID.")
            return

        # Step 2: Query API to get columns and data
        query_url = (
            f" https://keos.bcekmece.bel.tr/BELNET/gisapi/query/query?"
            f"queryname=vw_vet_hayvan_sahiplenme.sahiplenecek_hayvan&sessionid={session_id}"
        )

        resp = requests.get(query_url)
        resp.raise_for_status()
        data = resp.json()

        network = Network.objects.get(uid="9405571b-8df0-4ea6-80cf-5a4ff294874b")
        user = User.objects.get(username='bucep@bcekmece.bel.tr')

        rows = data.get("Rows", [])

        if not rows:
            self.stdout.write("No rows found in API response.")
            return

        for row in rows:
            object_id = self.get_value("vw_vet_hayvan_sahiplenme.objectid", row)
            if not object_id:
                continue

            cip_no = self.get_value("vw_vet_hayvan_sahiplenme.cip_no", row)
            breed = self.get_value("vw_vet_hayvan_sahiplenme.cins_adi", row)
            color = self.get_value("vw_vet_hayvan_sahiplenme.renk", row)
            gender = self.get_value("vw_vet_hayvan_sahiplenme.cinsiyet", row)
            behavior = self.get_value("vw_vet_hayvan_sahiplenme.davranis_sekli", row)
            animal_type = self.get_value("vw_vet_hayvan_sahiplenme.hayvan_turu", row)
            shelter = self.get_value("vw_vet_hayvan_sahiplenme.barinak_bilgisi", row)
            listing_no = self.get_value("vw_vet_hayvan_sahiplenme.ilan_no", row)
            adoption_status = self.get_value("vw_vet_hayvan_sahiplenme.sahiplik_durumu", row)
            dob_str = self.get_value("vw_vet_hayvan_sahiplenme.dogum_tarihi", row)
            files_value = self.get_value("vw_vet_hayvan_sahiplenme.files", row)

            # --- Parse birth date / age ---
            age_years = None
            if dob_str:
                from datetime import datetime
                try:
                    dob = datetime.fromisoformat(dob_str.replace("Z", ""))
                    age_years = round((datetime.now() - dob).days / 365, 1)
                except Exception:
                    age_years = None

            # --- Parse images if present ---
            images = []
            if files_value:
                import json
                try:
                    file_data = json.loads(files_value) if isinstance(files_value, str) else files_value
                    if isinstance(file_data, list):
                        images = [f.get("src") for f in file_data if isinstance(f, dict) and f.get("src")]
                except Exception:
                    images = []

            # --- Construct record ---
            description = (
                f"Çip Numarası: {cip_no}\n"
                f"Cins Adı: {breed}\n"
                f"Renk: {color}\n"
                f"Cinsiyet: {gender}\n"
                f"Davranış Şekli: {behavior}\n"
                f"Hayvan Türü: {animal_type}\n"
                f"Barınak Bilgisi: {shelter}\n"
                f"İlan Numarası: {listing_no}\n"
                f"Sahiplik Durumu: {'Sahiplendirildi' if bool(adoption_status) else 'Henüz Sahipsiz'}\n"
                f"Doğum Tarihi: {dob_str}\n"
                f"Yaş: {age_years} yıl\n"
            )

            if Post.objects.filter(network=network, meeting_id=object_id).exists():
                self.stdout.write(f"Skipped (exists): {object_id}")
                continue

            uploads = []
            if images:
                for img_url in images:
                    upload = Upload.create_from_url(img_url, owner=user)
                    upload.network = network
                    upload.save()
                    uploads.append(upload)

            # Create Post
            post, created = Post.objects.get_or_create(
                title = f"{gender} {breed} {animal_type}",
                defaults={
                    "body": description,
                    "network": network,
                    "author": user,
                    "type": Post.Types.ANIMAL_ADOPTION.value,
                    "meeting_id": object_id,
                    "state": Post.States.ACTIVE.value,
                    "category": Category.objects.get(slug="other")
                }
            )
            if created:
                for upload in uploads:
                    attachment = PostAttachment(post=post, upload=upload)
                    attachment.type = PostAttachment.AttachmentTypes.from_slug('photo')
                    attachment.save()
                self.stdout.write(f"Created: {post.title}")
            else:
                self.stdout.write(f"Skipped (exists): {post.title}")

            # Step 4: Print summary
        self.stdout.write(self.style.SUCCESS("Data fetch and save completed."))