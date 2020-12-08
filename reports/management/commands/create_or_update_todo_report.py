import dateutil.parser as dparser
from dateutil import relativedelta
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.db.models import Q
from django.conf import settings

from folders.models import Folder
from issues.models import ToDo
from reports.models import TodoReport

import json
import pika

import logging
logger = logging.getLogger("reports")


class Command(BaseCommand):
	help = "Create or update todo report"

	def handle(self, *args, **options):

		parameters = pika.URLParameters(settings.CELERY_BROKER_URL)
		connection = pika.BlockingConnection(parameters)

		channel = connection.channel()
		method_frame, header_frame, body = channel.basic_get('todo-reports')

		proccessed = []

		while body:
			data = json.loads(body)
			try:
				todo = ToDo.objects.using('reportdb').get(uid=data['todo_uid'])
			except:
				todo = None
			logger.info('Processing : %s' % todo)
			if todo and todo.folder_id and todo.assignee_id and not (todo.folder_id, todo.assignee_id) in proccessed:
				self.get_reports(todo, data['date'])
				proccessed.append((todo.folder_id, todo.assignee_id))
			else:
				proccessed.append((todo.folder_id, todo.assignee_id))
				
			channel.basic_ack(method_frame.delivery_tag)
			method_frame, header_frame, body = channel.basic_get('todo-reports')
		
		channel.close()
		connection.close()


	def get_reports(self, to_do, start_date):

		logger.info('get_reports %s' %to_do)

		start_date = dparser.parse(start_date).date()

		report_dict = {}
		for todo in ToDo.objects.using('reportdb').filter(Q(closed_date__date__gte=start_date) | 
							Q(created__date__gte=start_date)).filter(folder=to_do.folder, assignee=to_do.assignee):

			delay = None
			duration = None
			dev_time = None
			if not todo.closed_date or (todo.closed_date.date() >= start_date):
				if todo.repeat_cycle == 1:
					delay = '%s' % (start_date - todo.created.date()).days
				elif todo.repeat_cycle == 2:
					d1 = (start_date - timedelta(days=start_date.weekday()))
					d2 = (todo.created.date() - timedelta(days=todo.created.weekday()))
					delay = '%s' % (int(abs((d2 - d1).days)/7) if abs((d2 - d1).days) > 7 else 0)
				elif todo.repeat_cycle == 3:
					d1 = start_date.replace(day=1)
					d2 = todo.created.replace(day=1).date()
					delay = abs(relativedelta.relativedelta(d2,d1).days)
				elif todo.repeat_cycle == 4 and todo.one_off and (todo.one_off.date() <= start_date) :
					d1 = todo.created.date()
					d2 = todo.one_off.date()
					delay = abs(relativedelta.relativedelta(d2,d1).days)									

			if todo.closed_date:
				duration = (todo.closed_date.date() - todo.open_date.date()).days
				if todo.in_progress_date:
					dev_time = (todo.closed_date.date() - todo.in_progress_date.date()).days

			d = {
				'project': todo.project if todo.project_id else None,
				# 'product': todo.product.name if todo.product_id else None,
				'channel': todo.folder.channel if todo.folder.channel_id else None,
				'delay': delay,
				'created_count': 0,
				'closed_count':0,
				'duration': duration,
				'dev_time': dev_time
			}

			if not (start_date,todo.assignee,to_do.folder) in report_dict:
				d.update({'created_count': ToDo.objects.using('reportdb').filter(folder=to_do.folder, created__date=start_date, assignee=todo.assignee).count(),
				'closed_count': ToDo.objects.using('reportdb').filter(folder=to_do.folder, assignee=todo.assignee, closed_date__date=start_date).count()})
				report_dict[(start_date,todo.assignee,to_do.folder)] = [d]
			else:
				d.update({'created_count': ToDo.objects.using('reportdb').filter(folder=to_do.folder, created__date=start_date, assignee=todo.assignee).count(),
				'closed_count': ToDo.objects.using('reportdb').filter(folder=to_do.folder, assignee=todo.assignee, closed_date__date=start_date).count()})
				report_dict[(start_date,todo.assignee,to_do.folder)].append(d)
				
		self.create_or_update_report(report_dict)


	def create_or_update_report(self, report_dict):

		for i,j in report_dict.items():

			try:
				report_dict[(start_date,todo.assignee,to_do.folder)] = [d]
				delay = (sum([float(p['delay']) for p in j if p['delay']])/ float(len([float(p['delay']) for p in j if p['delay']])))
			except Exception as e:
				print (e, "Delay")
				delay = 0

			try:
				duration = (sum([float(p['duration']) for p in j if p['duration']]) / float(len([float(p['duration']) for p in j if p['duration']])))
			except Exception as e:
				print (e, 'duration')
				duration = 0

			try:
				dev_time = (sum([float(p['dev_time']) for p in j if p['dev_time']])/ float(len([float(p['dev_time']) for p in j if p['dev_time']])))
			except Exception as e:
				print (e, 'dev_time')
				dev_time = 0

			print (i, ":", round(delay,2), round(duration,2), round(dev_time,2), j[0]['created_count'], j[0]['closed_count'])

			obj, created = TodoReport.objects.get_or_create(
				day = i[0],
				user = i[1],
				todo_list = i[2])
			print (obj, j[0])

			obj.channel = j[0]['channel']
			obj.project = j[0]['project']
			obj.completion_count = j[0]['closed_count']
			obj.assignment_count = j[0]['created_count']
			obj.avg_time_delay = round(delay,2)
			obj.avg_duration = round(duration,2)
			obj.avg_dev_time = round(dev_time,2)
			obj.save()
			print ("================================================================================\n")
	