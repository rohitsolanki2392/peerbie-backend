from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.db.models import Q
from folders.models import Folder
from issues.models import ToDo
import dateutil.parser as dparser
from dateutil import relativedelta
import csv

class Command(BaseCommand):
	help = "Create report of existing data."

	def add_arguments(self, parser):
	    parser.add_argument('sample', nargs='+')

	def handle(self, *args, **options):


		with open('/home/user/todos-v4.csv', 'w') as f:
			r = csv.DictWriter(f, ['date', 'todo_uid', 'todo_list', 'assignee', 'created', 'open_date', 'one_off', 'closed_date', 
			'repeat_cycle', 'project', 'product', 'channel', 'delay', 'duration'])
			# r.writeheader(['date', 'todo_uid', 'todo_list', 'assignee', 'created', 'open_date', 'closed_date', 
			# 'repeat_cycle', 'project', 'product', 'channel'])

			for folder in Folder.objects.filter(collection_type=Folder.CollectionTypes.TODOLIST.value, channel__network__state=1):
				print ("Processing todolist : ", folder, "Total tasks : ", folder.todos.count())
				start_date = dparser.parse('2020-05-25').date()
				end_date = datetime.now().date()
				if folder.todos.exists():
					while start_date <= end_date:
						# print ("current : ", start_date)

						for todo in folder.todos.filter(Q(created__date__lte=start_date, closed_date__date__gte=start_date) | 
							Q(created__date__lte=start_date, closed_date__date__isnull=True)):

							delay = None
							duration = None
							if not todo.closed_date or (todo.closed_date.date() >= start_date):
								if todo.repeat_cycle == 1:
									delay = '%sd' % (start_date - todo.created.date()).days
								elif todo.repeat_cycle == 2:
									d1 = (start_date - timedelta(days=start_date.weekday()))
									d2 = (todo.created.date() - timedelta(days=todo.created.weekday()))
									delay = '%sw' % (int(abs((d2 - d1).days)/7) if abs((d2 - d1).days) > 7 else 0)
								elif todo.repeat_cycle == 3:
									d1 = start_date.replace(day=1)
									d2 = todo.created.replace(day=1).date()
									delay = abs(relativedelta.relativedelta(d2,d1))
								elif todo.repeat_cycle == 4 and todo.one_off and (todo.one_off.date() <= start_date) :
									d1 = todo.created.date()
									d2 = todo.one_off.date()
									delay = abs(relativedelta.relativedelta(d2,d1))									

							if todo.closed_date:
								duration = (todo.closed_date.date() - todo.open_date.date()).days


							d = {
								'date': start_date,
								'todo_uid': todo.uid,
								'todo_list': folder.name,
								'assignee': todo.assignee.profile.get_full_name if todo.assignee else None,
								'created': todo.created,
								'open_date': todo.open_date,
								'one_off': todo.one_off,
								'closed_date': todo.closed_date,
								'repeat_cycle': ToDo.RepeatCycles.to_slug(todo.repeat_cycle),
								'project': todo.project.name if todo.project_id else None,
								'product': todo.product.name if todo.product_id else None,
								'channel': todo.channel.name if todo.channel_id else None,
								'delay': delay,
								'duration': duration
							}
							r.writerow(d)


						start_date = start_date + timedelta(days=1)
						# print ("new : ", start_date)
						# print ("++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++")

