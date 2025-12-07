from __future__ import print_function
import datetime
import os.path
import pytz
from dateutil import parser

import json
import requests
from django.conf import settings
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from utils.oauth import googleoauth, msoauth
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
        provider__in=[IdentityProvider.Providers.GOOGLE.value, IdentityProvider.Providers.AZURE_AD.value]
    ).first()
    
    if not idp:
        print("Google/MS calendar not connected for this network")
        return False, '', None 
    
    calendar_id = idp.token_info.get('email', 'primary')
    preferred_dates = data.get('preferred_dates', [])
    
    if not preferred_dates:
        print("No preferred dates provided")
        return False, '', None  

    if idp.provider == IdentityProvider.Providers.GOOGLE.value:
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
    elif idp.provider == IdentityProvider.Providers.AZURE_AD.value:
        # Extract meeting details from data
        meeting_details = {
            'summary': data.get('meeting_title', data.get('summary', 'Meeting')),
            'description': data.get('meeting_description', data.get('description', '')),
            'attendees': data.get('attendees', []),
            'location': data.get('location', ''),
            'add_meet_link': data.get('add_meet_link', True),
            'send_notifications': data.get('send_notifications', False)
        }
        
        result = check_availability_and_book_microsoft(
            calendar_id=calendar_id,
            preferred_dates=preferred_dates,
            network_id=network.uid,
            meeting_details=meeting_details,
            timezone=network.timezone or 'UTC'
        )
        
        print(f"Booking result: {result['message']}")
        
        if result['success']:
            print(f"Event created: {result['event'].get('webLink', 'N/A')}")
        
        return result['success'], result['event'], result['message']

    return False, '', None


def refresh_microsoft_token(spt):
    """Refreshes the Microsoft Graph API token."""
    token_info = spt.token_info
    if token_info.get("refresh_token"):
        token = token_info["refresh_token"]
        try:
            refreshed_token_info = msoauth.refresh_token(token, settings.AZURE_SCOPE_2)
            
            # Update token info
            new_token = spt.token_info
            new_token["expiry"] = (datetime.datetime.now() + datetime.timedelta(seconds=refreshed_token_info["expires_in"])).strftime(
                "%Y-%m-%dT%H:%M:%S"
            )
            new_token["token"] = refreshed_token_info["access_token"]
            new_token["access_token"] = refreshed_token_info["access_token"]
            if "refresh_token" in refreshed_token_info:
                new_token["refresh_token"] = refreshed_token_info["refresh_token"]
                
            spt.token_info = new_token
            spt.save()
            return new_token
        except Exception as e:
            print(f"Error refreshing Microsoft token: {e}")
            return None
    return None

def check_availability_and_book_microsoft(calendar_id, preferred_dates, network_id, meeting_details=None, timezone='UTC'):
    """
    Check availability for preferred time slots and book a meeting in the first available slot using Microsoft Graph API.
    """
    # Handle numeric timezone values (e.g. '5.50' or '-8.0')
    try:
        offset_val = float(str(timezone))
        # It is a number, find matching IANA timezone
        mapped_tz = 'UTC'
        target_offset = int(round(offset_val * 3600))
        
        for tz_name in pytz.common_timezones:
            try:
                tz = pytz.timezone(tz_name)
                now = datetime.datetime.now(tz)
                if int(now.utcoffset().total_seconds()) == target_offset:
                    mapped_tz = tz_name
                    # Prefer 'Asia/Kolkata' for 5.5 as it is a common user base
                    if target_offset == 19800 and 'Kolkata' in tz_name:
                        break
                    # For others, break on first match
                    if target_offset != 19800:
                        break
            except:
                continue
        
        print(f"Mapped numeric timezone {timezone} to {mapped_tz}")
        timezone = mapped_tz
        
    except ValueError:
        # Not a number, assume it's already a valid timezone name
        pass

    provider = IdentityProvider.Providers.AZURE_AD.value
    
    # Get credentials
    if IdentityProvider.objects.filter(network_id=network_id, provider=provider).exists():
        spt = IdentityProvider.objects.filter(network_id=network_id, provider=provider).first()
        token_info = spt.token_info
        
        # Check if token needs refresh based on expiry
        expires_in = datetime.datetime.strptime(token_info["expiry"], "%Y-%m-%dT%H:%M:%S")
        if not token_info or expires_in < datetime.datetime.now():
            token_info = refresh_microsoft_token(spt)
            if not token_info:
                 return {
                    'success': False,
                    'message': 'Microsoft token expired and failed to refresh',
                    'booked_slot': None,
                    'event': None
                }
                
        access_token = token_info["access_token"]
    else:
        return {
            'success': False,
            'message': 'Microsoft calendar not connected',
            'booked_slot': None,
            'event': None
        }

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Prefer": f'outlook.timezone="{timezone}"'
    }

    # If calendar_id is 'primary' (default from get('email', 'primary')), fetch the actual email
    if calendar_id == 'primary':
        # Try to get email from token_info first
        if token_info.get('id_token_claims') and token_info['id_token_claims'].get('preferred_username'):
            calendar_id = token_info['id_token_claims']['preferred_username']
            print(f"Using Microsoft user email from token claims: {calendar_id}")
        else:
            # Retry logic for fetching profile
            for attempt in range(2):
                try:
                    me_url = "https://graph.microsoft.com/v1.0/me"
                    me_response = requests.get(me_url, headers=headers)
                    
                    if me_response.status_code == 401 and attempt == 0:
                        print("Got 401 fetching profile, refreshing token...")
                        token_info = refresh_microsoft_token(spt)
                        if token_info:
                            access_token = token_info["access_token"]
                            headers["Authorization"] = f"Bearer {access_token}"
                            continue
                        else:
                            break

                    if me_response.status_code == 200:
                        me_data = me_response.json()
                        calendar_id = me_data.get('userPrincipalName') or me_data.get('mail')
                        print(f"Fetched Microsoft user email: {calendar_id}")
                        break
                    else:
                        print(f"Error fetching user profile: {me_response.status_code} {me_response.text}")
                        if attempt == 1:
                            return {
                                'success': False,
                                'message': f'Failed to fetch user profile: {me_response.text}',
                                'booked_slot': None,
                                'event': None
                            }
                except Exception as e:
                    print(f"Exception fetching user profile: {e}")
                    if attempt == 1:
                        return {
                            'success': False,
                            'message': f'Exception fetching user profile: {str(e)}',
                            'booked_slot': None,
                            'event': None
                        }

    try:
        from dateutil import parser
        
        for slot in preferred_dates:
            try:
                # Parse the ISO datetime strings
                start_dt = parser.isoparse(slot['start_date'])
                end_dt = parser.isoparse(slot['end_date'])
                
                # Convert to the target timezone
                try:
                    target_tz = pytz.timezone(timezone)
                    
                    # Ensure datetimes are timezone aware (assume network timezone if naive)
                    if start_dt.tzinfo is None:
                        start_dt_local = target_tz.localize(start_dt)
                    else:
                        start_dt_local = start_dt.astimezone(target_tz)
                        
                    if end_dt.tzinfo is None:
                        end_dt_local = target_tz.localize(end_dt)
                    else:
                        end_dt_local = end_dt.astimezone(target_tz)
                    
                except Exception as e:
                    print(f"Error converting timezone {timezone}: {e}. Falling back to UTC.")
                    target_tz = pytz.utc
                    if start_dt.tzinfo is None:
                        start_dt_local = target_tz.localize(start_dt)
                    else:
                        start_dt_local = start_dt.astimezone(target_tz)
                    
                    if end_dt.tzinfo is None:
                        end_dt_local = target_tz.localize(end_dt)
                    else:
                        end_dt_local = end_dt.astimezone(target_tz)
                    timezone = 'UTC'

                # Check availability using getSchedule
                # https://graph.microsoft.com/v1.0/me/calendar/getSchedule
                
                # Microsoft Graph expects the dateTime to be the "wall clock" time in the specified timeZone.
                # We use replace(tzinfo=None) to strip the offset so isoformat() returns just the local time string.
                
                schedule_body = {
                    "schedules": [calendar_id],
                    "startTime": {
                        "dateTime": start_dt_local.replace(tzinfo=None).isoformat(),
                        "timeZone": timezone
                    },
                    "endTime": {
                        "dateTime": end_dt_local.replace(tzinfo=None).isoformat(),
                        "timeZone": timezone
                    },
                    "availabilityViewInterval": 15 # Check in 15 min intervals
                }
                
                schedule_url = "https://graph.microsoft.com/v1.0/me/calendar/getSchedule"
                
                # Retry logic for getSchedule
                for attempt in range(2):
                    response = requests.post(schedule_url, headers=headers, json=schedule_body)
                    
                    if response.status_code == 401 and attempt == 0:
                        print("Got 401 checking availability, refreshing token...", response.text,"=======")
                        token_info = refresh_microsoft_token(spt)
                        if token_info:
                            access_token = token_info["access_token"]
                            headers["Authorization"] = f"Bearer {access_token}"
                            continue
                        else:
                            break
                    
                    if response.status_code != 200:
                        print(f"Error checking availability: {response.status_code} {response.text}")
                        if attempt == 1:
                            pass # Continue to next slot or break?
                        break # Break inner loop to continue to next slot (or retry if logic allowed)
                    
                    schedule_data = response.json()
                    if not schedule_data.get('value'):
                        print(f"No schedule data returned for {calendar_id}")
                        break
                        
                    # Check if the user is free
                    is_available = True
                    for schedule in schedule_data['value']:
                        if schedule['scheduleId'] == calendar_id:
                            availability_view = schedule.get('availabilityView', '')
                            if any(c != '0' for c in availability_view):
                                is_available = False
                                break
                    
                    if is_available:
                        # Book the meeting
                        event_body = {
                            "subject": meeting_details.get('summary', 'Meeting') if meeting_details else 'Meeting',
                            "body": {
                                "contentType": "HTML",
                                "content": meeting_details.get('description', '') if meeting_details else ''
                            },
                            "start": {
                                "dateTime": start_dt_local.replace(tzinfo=None).isoformat(),
                                "timeZone": timezone
                            },
                            "end": {
                                "dateTime": end_dt_local.replace(tzinfo=None).isoformat(),
                                "timeZone": timezone
                            },
                            "location": {
                                "displayName": meeting_details.get('location', '') if meeting_details else ''
                            },
                            "attendees": []
                        }
                        
                        # Add attendees
                        if meeting_details and meeting_details.get('attendees'):
                            for email in meeting_details['attendees']:
                                event_body["attendees"].append({
                                    "emailAddress": {
                                        "address": email,
                                        "name": email # Use email as name for now
                                    },
                                    "type": "required"
                                })
                                
                        # Add online meeting if requested
                        if meeting_details and meeting_details.get('add_meet_link', False):
                            event_body["isOnlineMeeting"] = True
                            event_body["onlineMeetingProvider"] = "teamsForBusiness"

                        events_url = "https://graph.microsoft.com/v1.0/me/events"
                        
                        # Retry logic for create event
                        for create_attempt in range(2):
                            create_response = requests.post(events_url, headers=headers, json=event_body)
                            
                            if create_response.status_code == 401 and create_attempt == 0:
                                print("Got 401 creating event, refreshing token...")
                                token_info = refresh_microsoft_token(spt)
                                if token_info:
                                    access_token = token_info["access_token"]
                                    headers["Authorization"] = f"Bearer {access_token}"
                                    continue
                                else:
                                    break

                            if create_response.status_code == 201:
                                created_event = create_response.json()
                                return {
                                    'success': True,
                                    'message': f'Meeting booked successfully from {start_dt.strftime("%Y-%m-%d %H:%M")} to {end_dt.strftime("%H:%M")}',
                                    'booked_slot': slot,
                                    'event': created_event
                                }
                            else:
                                print(f"Error creating event: {create_response.status_code} {create_response.text}")
                                break # Break create retry loop
                        
                        break # Break schedule retry loop as we attempted to book
                    else:
                            break # Break schedule retry loop, slot is busy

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


