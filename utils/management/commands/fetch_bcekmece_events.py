import requests
from datetime import datetime
from django.core.management.base import BaseCommand
from django.contrib.gis.geos import Point
from django.utils import timezone
from bs4 import BeautifulSoup
from zoneinfo import ZoneInfo
import pytz

from posts.models import Post, Category, PostAttachment
from uploads.models import Upload
from networks.models import Network
from django.contrib.auth.models import User

class Command(BaseCommand):
    help = "Fetches events from biletapi2 POST endpoint and creates Post instances"

    def handle(self, *args, **options):
        url = "https://biletapi2.bcekmece.bel.tr/api/PublicApi/getEtkinlikler"
        
        # Request Payload for POST
        payload = {
            "arama": None,
            "kategori_id": None,
            "mekan_id": None,
            "tarih_id": None,
            "yoksa_gecmis_getir": False,
            "page": 1,
            "page_size": 50,  # Increased to fetch more at once
            "cache_key": "SABIT_DEGER",
            "cache_minutes": 5
        }

        network = Network.objects.get(uid="9405571b-8df0-4ea6-80cf-5a4ff294874b")
        user = User.objects.get(username='bucep@bcekmece.bel.tr')

        self.stdout.write(f"Fetching data from {url}...")
        
        try:
            resp = requests.post(url, json=payload)
            resp.raise_for_status()
            activities = resp.json()
        except Exception as e:
            self.stderr.write(f"API Request failed: {e}")
            return

        for activity in activities:
            meeting_id = str(activity["id"])
            
            if Post.objects.filter(network=network, meeting_id=meeting_id).exists():
                self.stdout.write(f"Skipped (exists): {activity['adi']}")
                continue

            # Handle Seanslar (Sessions)
            seanslar = activity.get("seanslar", [])
            if not seanslar:
                self.stdout.write(f"Skipped (no sessions): {activity['adi']}")
                continue
            
            # Use the first session date
            # Format: "2026-01-09T09:00:00Z"
            dt_str = seanslar[0]["tarih"]
            try:
                # Parse as naive datetime (API gives local Turkey time)
                dt_local = datetime.fromisoformat(dt_str.replace('Z', ''))

                # Attach Turkey timezone
                dt_tr = dt_local.replace(tzinfo=ZoneInfo("Europe/Istanbul"))

                # Convert to UTC
                dt_utc = dt_tr.astimezone(ZoneInfo("UTC"))

            except Exception as err:
                self.stderr.write(f"Error parsing datetime for {activity['adi']}: {err}")
                continue

            # Prepare Point (lon, lat)
            # Note: Checking API values - usually Longitude is ~28 and Latitude is ~41 for Istanbul
            try:
                point = Point(
                    float(activity["mekan_longitude"]),
                    float(activity["mekan_latitude"])
                )
            except (TypeError, ValueError, KeyError) as err:
                self.stderr.write(f"Invalid coordinates for {activity['adi']}: {err}")
                point = None

            # Process HTML Content
            html_text = activity.get("icerik") or ""
            soup = BeautifulSoup(html_text, "html.parser")
            plain_text = soup.get_text(separator="\n", strip=True)
            
            # Handle Image Upload
            photo_url = activity.get("gorsel")
            upload = None
            if photo_url:
                try:
                    upload = Upload.create_from_url(photo_url, owner=user)
                    upload.network = network
                    upload.save()
                except Exception as e:
                    self.stderr.write(f"Image upload failed for {photo_url}: {e}")

            # Create Post
            post, created = Post.objects.get_or_create(
                meeting_id=meeting_id,
                network=network,
                defaults={
                    "title": activity["adi"],
                    "starts": dt_utc,
                    "venue_name": activity["mekan_adi"],
                    "point": point,
                    "link": activity.get("url"),
                    "body": plain_text,
                    "author": user,
                    "type": Post.Types.EVENT.value,
                    "state": Post.States.ACTIVE.value,
                    "category": Category.objects.get(slug="events")
                }
            )

            if created:
                if upload:
                    attachment = PostAttachment(post=post, upload=upload)
                    attachment.type = PostAttachment.AttachmentTypes.from_slug('photo')
                    attachment.save()
                self.stdout.write(self.style.SUCCESS(f"Created: {post.title}"))
            else:
                self.stdout.write(f"Skipped: {post.title}")