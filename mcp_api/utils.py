from __future__ import print_function
import datetime
import os.path
import pytz
from dateutil import parser

from django.conf import settings
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from utils.oauth import googleoauth
from users.models import IdentityProvider

GOOGLE_OAUTH_CLIENT_ID = settings.GOOGLE_OAUTH_CLIENT_ID
GOOGLE_OAUTH_CLIENT_SECRET = settings.GOOGLE_OAUTH_CLIENT_SECRET
# GOOGLE_OAUTH_SCOPE = "+".join(settings.GOOGLE_OAUTH_SCOPE)


# If modifying scopes, delete the file token.json and re-run.
SCOPES = ['https://www.googleapis.com/auth/calendar.freebusy', 'https://www.googleapis.com/auth/calendar.events']




def check_availability_and_book(calendar_id, preferred_dates, network_id, meeting_details=None):
    """
    Check availability for preferred time slots and book a meeting in the first available slot.
    
    Args:
        calendar_id (str): The ID of the calendar (e.g., email address or 'primary').
        preferred_dates (list): List of dicts with 'start_date' and 'end_date' in ISO format.
        network_id: The network ID for authentication.
        meeting_details (dict): Optional meeting details (summary, description, attendees, etc.)
    
    Returns:
        dict: {
            'success': bool,
            'message': str,
            'booked_slot': dict or None,
            'event': dict or None
        }
    """
    creds = None
    provider = IdentityProvider.Providers.GOOGLE.value
    
    # Get credentials
    if IdentityProvider.objects.filter(network_id=network_id, provider=provider).exists():
        spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
        token_info = spt.token_info
        token_info.update({
            "client_id": GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
        })
        scopes = '+'.join(token_info.get('scope', ' '.join(SCOPES)).split(','))
        creds = Credentials.from_authorized_user_info(token_info, scopes)
        
        # Refresh token if needed
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                from datetime import datetime, timedelta
                token = creds.refresh_token
                token_info_refresh = googleoauth.refresh_token(
                    GOOGLE_OAUTH_CLIENT_ID, 
                    GOOGLE_OAUTH_CLIENT_SECRET, 
                    token
                )
                spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
                new_token = spt.token_info
                new_token["expiry"] = (datetime.now() + timedelta(seconds=token_info_refresh["expires_in"])).strftime(
                    "%Y-%m-%dT%H:%M:%S"
                )
                new_token["token"] = token_info_refresh["access_token"]
                new_token["access_token"] = token_info_refresh["access_token"]
                spt.token_info = new_token
                spt.save()

                new_token.update({
                    "client_id": GOOGLE_OAUTH_CLIENT_ID,
                    "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
                })
                creds = Credentials.from_authorized_user_info(new_token, scopes)
    else:
        return {
            'success': False,
            'message': 'Google calendar not connected',
            'booked_slot': None,
            'event': None
        }
    
    try:
        service = build('calendar', 'v3', credentials=creds)
        
        # Parse preferred dates and check availability
        from dateutil import parser
        
        for slot in preferred_dates:
            try:
                # Parse the ISO datetime strings
                start_dt = parser.isoparse(slot['start_date'])
                end_dt = parser.isoparse(slot['end_date'])
                
                # Get timezone name - Google Calendar needs IANA timezone names
                # If the datetime has a timezone, try to get its name
                if start_dt.tzinfo:
                    # Try to get the timezone name (e.g., 'Asia/Kolkata')
                    if hasattr(start_dt.tzinfo, 'zone'):
                        time_zone = start_dt.tzinfo.zone
                    else:
                        # If no zone attribute, try to infer from tzname
                        tz_name = start_dt.tzinfo.tzname(start_dt)
                        if tz_name and tz_name != 'UTC' and '+' not in tz_name and '-' not in tz_name:
                            time_zone = tz_name
                        else:
                            # Default to Asia/Kolkata for +05:30 offset, otherwise UTC
                            offset = start_dt.utcoffset()
                            if offset and offset.total_seconds() == 19800:  # +05:30 in seconds
                                time_zone = 'Asia/Kolkata'
                            else:
                                time_zone = 'UTC'
                else:
                    time_zone = 'UTC'
                
                # Check free/busy for this slot
                body = {
                    "timeMin": start_dt.isoformat(),
                    "timeMax": end_dt.isoformat(),
                    "timeZone": time_zone,
                    "items": [{"id": calendar_id}]
                }
                
                freebusy_result = service.freebusy().query(body=body).execute()
                calendars = freebusy_result.get('calendars', {})
                busy_times = calendars.get(calendar_id, {}).get('busy', [])
                
                # If no busy times, this slot is available
                if not busy_times:
                    # Book the meeting in this slot
                    event_body = {
                        'summary': meeting_details.get('summary', 'Meeting') if meeting_details else 'Meeting',
                        'description': meeting_details.get('description', '') if meeting_details else '',
                        'start': {
                            'dateTime': start_dt.isoformat(),
                            'timeZone': time_zone,
                        },
                        'end': {
                            'dateTime': end_dt.isoformat(),
                            'timeZone': time_zone,
                        },
                    }
                    
                    # Add attendees if provided
                    if meeting_details and meeting_details.get('attendees'):
                        event_body['attendees'] = [
                            {'email': email} for email in meeting_details['attendees']
                        ]
                    
                    # Add location if provided
                    if meeting_details and meeting_details.get('location'):
                        event_body['location'] = meeting_details['location']
                    
                    # Add conferencing if requested
                    if meeting_details and meeting_details.get('add_meet_link', False):
                        import time
                        event_body['conferenceData'] = {
                            'createRequest': {
                                'requestId': f"meet-{time.time()}",
                                'conferenceSolutionKey': {'type': 'hangoutsMeet'}
                            }
                        }
                    
                    # Create the event
                    created_event = service.events().insert(
                        calendarId=calendar_id,
                        body=event_body,
                        conferenceDataVersion=1 if (meeting_details and meeting_details.get('add_meet_link')) else 0,
                        sendUpdates='all' if (meeting_details and meeting_details.get('send_notifications', True)) else 'none'
                    ).execute()
                    
                    return {
                        'success': True,
                        'message': f'Meeting booked successfully from {start_dt.strftime("%Y-%m-%d %H:%M")} to {end_dt.strftime("%H:%M")}',
                        'booked_slot': slot,
                        'event': created_event
                    }
                else:
                    print(f"Slot {start_dt} to {end_dt} is busy. Checking next slot...")
                    
            except Exception as slot_error:
                print(f"Error processing slot {slot}: {slot_error}")
                continue
        
        # No available slots found
        return {
            'success': False,
            'message': 'No available slots found in the preferred times',
            'booked_slot': None,
            'event': None
        }
        
    except Exception as error:
        print(f'An error occurred: {error}')
        return {
            'success': False,
            'message': f'Error: {str(error)}',
            'booked_slot': None,
            'event': None
        }


def schedule_meeting_fn(data, network):
    """
    Main function to schedule a meeting based on preferred dates.
    
    Args:
        data (dict): Contains 'preferred_dates' and optional meeting details
        network: Network object with timezone and id
    
    Returns:
        bool: True if meeting was scheduled successfully, False otherwise
    """
    print(f"Schedule meeting request: {data}")
    
    idp = IdentityProvider.objects.filter(
        network_id=network.uid, 
        provider=IdentityProvider.Providers.GOOGLE.value
    ).first()
    
    if not idp:
        print("Google calendar not connected for this network")
        return False, '', None 
    
    calendar_id = idp.token_info.get('email', 'primary')
    preferred_dates = data.get('preferred_dates', [])
    
    if not preferred_dates:
        print("No preferred dates provided")
        return False, '', None  
    # Extract meeting details from data
    meeting_details = {
        'summary': data.get('meeting_title', data.get('summary', 'Meeting')),
        'description': data.get('meeting_description', data.get('description', '')),
        'attendees': data.get('attendees', []),
        'location': data.get('location', ''),
        'add_meet_link': data.get('add_meet_link', True),
        'send_notifications': data.get('send_notifications', False)
    }
    
    # Check availability and book
    result = check_availability_and_book(
        calendar_id=calendar_id,
        preferred_dates=preferred_dates,
        network_id=network.uid,
        meeting_details=meeting_details
    )
    
    print(f"Booking result: {result['message']}")
    
    if result['success']:
        print(f"Event created: {result['event'].get('htmlLink', 'N/A')}")
    
    return result['success'], result['event'], result['message']


