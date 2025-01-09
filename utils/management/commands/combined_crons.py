
# from multiprocessing import Pool
# import subprocess

# def run_command(command):
#     subprocess.run(["python", "manage.py", command])

# commands = [
#     "created_todolist_posts", "create_repeated_todos", 
#     "create_or_update_todo_report", "process_visited_logs",
#     "update_product_indicator"
#     ]

# with Pool(processes=len(commands)) as pool:
#     pool.map(run_command, commands)


from django.core.management import call_command


commands = [
    "send_reminders", "created_todolist_posts", "create_repeated_todos", 
    "create_or_update_todo_report", "process_visited_logs",
    "update_product_indicator"
    ]


for command in commands:
    call_command(command)