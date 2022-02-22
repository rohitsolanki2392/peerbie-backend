from datetime import datetime, timedelta

from django.utils import translation
from django.utils.text import slugify
from django.utils.translation import ugettext as _
from folders.models import ToDoList, Folder
from generic.models import Section, SectionAttachments
from issues.models import Project, ToDo
from networks.models import Member
# from django_replicated.decorators import use_master

WELCOME_TASKS_KEY = 0
START_END_DAY_KEY = 1
TEAMS_KEY = 2
TASKS_KEY = 3
PROJECTS_SECTION_KEY = 4
COLLECTIONS_SECTION_KEY = 5
FINAL_TASKS_SECTION_KEY = 6
BASIC_ADMIN_KEY = 7
USER_PROVISIONING_KEY = 8
PRODUCT_MANAGEMENT_KEY = 9
CUSTOMER_MANAGEMENT_KEY = 10


#  USER TASKS BEGINS
WELCOME_TASKS_SECTION = [
    _("Check out all pages on the web."),
    _("Download the mobile app."),
    _("Checkout the mobile app."),
    _("Check out the resources section."),
    _("Update your profile image."),
    _("Update your role definition"),
    _("Invite your coworkers."),

]
START_END_DAY_SECTION = [
    _("Watch video for Start & End Day in resources."),
    _("Start your day."),
    _("End your day."),

]
TEAMS_SECTION = [
    _("Watch teams video in resources."),
    _("Check out teams page."),
    _("Create your first team"),
    _("Post your first message to your team."),

]
TASKS_SECTION = [
    _("Watch tasks video in resources."),
    _("Add your first task."),
    _("Assign a task to your teammate in your team."),
    _("Close your task"),
]
PROJECTS_SECTION = [
    _("Watch projects video in resources."),
    _("Create a project for your team."),
    _("Create a task inside the project."),
    _("Check out project views."),
    _("Delete your test project when done."),
]
COLLECTIONS_SECTION = [
    _("Check out the Collections video in resources"),
    _("Create your first collection for your team."),
    _("Add some photos to your collection."),
    _("Archive your test collection if not needed."),
]
FINAL_TASKS_SECTION = [
    _("Connect your Zoom Account."),
    _("Schedule a zoom conference with your team in the app."),
    _("Share something into the app as a task."),
    _("Check out Performance table."),
]
#  USER TASKS ENDS
#  ADMIN TASKS BEGINS
BASIC_ADMIN_SECTION = [
    _("Check out Admin videos in resources."),
    _("Add company logo in Basic section."),
    _("Update timezone information."),
    _("Check out other features in Basic admin."),
    _("Check out Advanced Admin videos in resources."),
    _("Check out other features in Advanced section"),
]
USER_PROVISIONING_SECTION = [
    _("Watch video for G suite video in resources."),
    _("Watch video for Active Directory in resources."),
    _("Follow the instructions on the screen."),
    _("Complete user invitation to your workspace."),
]
PRODUCT_MANAGEMENT_SECTION = [
    _("Watch video for products in resources."),
    _("Create product teams."),
    _("Create products for the right teams."),
    _("Create your first product requirement"),
]
CUSTOMER_MANAGEMENT_SECTION = [
    _("Watch video for customers in resources."),
    _("Adjust visibility settings for customers."),
    _("Add your first customer into the system."),
    _("Open board view from web app."),
    _("Drag and drop customer."),

]
#  ADMIN TASKS ENDS
CUSTOMER_SECTIONS_LIST = [
    WELCOME_TASKS_KEY, START_END_DAY_KEY, TEAMS_KEY, TASKS_KEY,
    PROJECTS_SECTION_KEY, COLLECTIONS_SECTION_KEY, FINAL_TASKS_SECTION_KEY]
ADMIN_SECTIONS_LIST = [
    BASIC_ADMIN_KEY, USER_PROVISIONING_KEY,
    PRODUCT_MANAGEMENT_KEY, CUSTOMER_MANAGEMENT_KEY]

TASK_DUE_DAYS = {
    0: [WELCOME_TASKS_KEY, START_END_DAY_KEY, BASIC_ADMIN_KEY],
    1: [TEAMS_KEY, USER_PROVISIONING_KEY],
    2: [],
    3: [TASKS_KEY, ],
    4: [],
    5: [PROJECTS_SECTION_KEY, PRODUCT_MANAGEMENT_KEY],
    6: [],
    7: [COLLECTIONS_SECTION_KEY, CUSTOMER_MANAGEMENT_KEY],
    8: [FINAL_TASKS_SECTION_KEY],
}
SECTION_TITLES = {
    WELCOME_TASKS_KEY: _("Welcome Tasks"),
    START_END_DAY_KEY: _("Start and End Day"),
    TEAMS_KEY: _("Teams"),
    TASKS_KEY: _("Tasks"),
    PROJECTS_SECTION_KEY: _("Projects"),
    COLLECTIONS_SECTION_KEY: _("Collections"),
    FINAL_TASKS_SECTION_KEY: _("Final Tasks"),
    BASIC_ADMIN_KEY: _("Basic Admin"),
    USER_PROVISIONING_KEY: _("User Provisioning"),
    PRODUCT_MANAGEMENT_KEY: _("Product Management"),
    CUSTOMER_MANAGEMENT_KEY: _("Customer Management:")
}
SECTION_MAPS = {
    WELCOME_TASKS_KEY: WELCOME_TASKS_SECTION,
    START_END_DAY_KEY: START_END_DAY_SECTION,
    TEAMS_KEY: TEAMS_SECTION,
    TASKS_KEY: TASKS_SECTION,
    PROJECTS_SECTION_KEY: PROJECTS_SECTION,
    COLLECTIONS_SECTION_KEY: COLLECTIONS_SECTION,
    FINAL_TASKS_SECTION_KEY: FINAL_TASKS_SECTION,
    BASIC_ADMIN_KEY: BASIC_ADMIN_SECTION,
    USER_PROVISIONING_KEY: USER_PROVISIONING_SECTION,
    PRODUCT_MANAGEMENT_KEY: PRODUCT_MANAGEMENT_SECTION,
    CUSTOMER_MANAGEMENT_KEY: CUSTOMER_MANAGEMENT_SECTION
}
PROJECT_TITLE = "Learning PeerBie Project"
TRANSLATED_PROJ_TITLE = _('Learning PeerBie Project')


# @use_master
def create_sample_project_tasks_member(member_uid):
    """Create preset tasks for member."""
    member = Member.objects.get(pk=member_uid)
    user = member.user
    todo_list = ToDoList.objects.filter(uid=member.todolist_id).first()
    if not todo_list:
        todo_list = Folder.objects.get_or_create(
            name=_('My Todo List'), network=member.network,
            status_post=False,
            repeat_cycle=Folder.RepeatCycles.DAILY.value,
            user=member.user, collaboration=False, visible=False,
            issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
    network = member.network
    translation.activate(user.profile.language.code)
    start_date = datetime.now()
    end_date = start_date + timedelta(days=30)
    slug = slugify(PROJECT_TITLE)
    if Project.objects.filter(slug=slug, network=network, user=user).exists():
        print("Template exits.")
        return
    project = Project(name=_(PROJECT_TITLE), slug=slug)
    project.start_date = start_date
    project.end_date = end_date
    project.network = network
    project.user = user
    project.save()
    project.custom_privacy = [user.id]
    project.visible_users.add(user)
    project.save()
    # Create Sections
    order = 0
    for section_key in CUSTOMER_SECTIONS_LIST:

        name = SECTION_TITLES[section_key]
        slug = slugify(name)
        section = Section(user=user, name=_(name), slug=slug, network=network)
        # section.todo = todo
        section.project = project
        section.order = order
        order += 1

        section.save()
        todo_order = 0
        for todo_name in SECTION_MAPS[section_key]:
            due_days = get_key_from_values_list(TASK_DUE_DAYS, section_key)
            todo = ToDo(title=_(todo_name), type=ToDo.Types.TODO.value,
                        network=network, content_privacy=[user.id],
                        order=todo_order, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
                        status=ToDo.Status.OPEN.value, priority=ToDo.PriorityType.NONE.value,
                        user=network.admin or user, assignee=user
                        )
            todo.one_off = start_date + timedelta(days=due_days)
            todo.custom_privacy = [user.id]
            todo.save()
            todo.visible_users.add(user)
            todo.save()
            if todo_list:
                todo_list.todo_set.add(todo)
                todo_list.save()
            attachment = SectionAttachments(
                network=network, section=section, todo=todo,
                order=todo_order, project=project)
            attachment.save()

            todo_order += 1

    translation.deactivate()


# @use_master
def create_sample_project_tasks_admin(member_uid):
    """Create preset tasks for admin."""

    member = Member.objects.get(pk=member_uid)
    user = member.user
    todo_list = ToDoList.objects.filter(uid=member.todolist_id).first()
    if not todo_list:
        todo_list = Folder.objects.get_or_create(
            name=_('My Todo List'), network=member.network,
            status_post=False,
            repeat_cycle=Folder.RepeatCycles.DAILY.value,
            user=member.user, collaboration=False, visible=False,
            issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
    network = member.network
    translation.activate(user.profile.language.code)
    start_date = datetime.now()
    end_date = start_date + timedelta(days=30)
    slug = slugify(PROJECT_TITLE)
    if Project.objects.filter(slug=slug, network=network, user=user).exists():
        print("Template exits.")
        return
    project = Project(name=_(PROJECT_TITLE), slug=slug)
    project.start_date = start_date
    project.end_date = end_date
    project.network = network
    project.user = user
    project.save()
    project.custom_privacy = [user.id]
    project.visible_users.add(user)
    project.save()
    # Create Sections
    order = 0
    sections = CUSTOMER_SECTIONS_LIST + ADMIN_SECTIONS_LIST
    for section_key in sections:

        name = SECTION_TITLES[section_key]
        slug = slugify(name)
        section = Section(user=user, name=_(name), slug=slug, network=network)
        # section.todo = todo
        section.project = project
        section.order = order
        order += 1

        section.save()
        todo_order = 0
        for todo_name in SECTION_MAPS[section_key]:
            due_days = get_key_from_values_list(TASK_DUE_DAYS, section_key)
            todo = ToDo(title=_(todo_name), type=ToDo.Types.TODO.value,
                        network=network, content_privacy=[user.id],
                        order=todo_order, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
                        status=ToDo.Status.OPEN.value, priority=ToDo.PriorityType.NONE.value,
                        user=network.admin or user, assignee=user
                        )
            todo.one_off = start_date + timedelta(days=due_days)
            todo.custom_privacy = [user.id]
            todo.save()
            todo.visible_users.add(user)
            todo.save()
            if todo_list:
                todo_list.todo_set.add(todo)
                todo_list.save()
            attachment = SectionAttachments(
                network=network, section=section, todo=todo,
                order=todo_order, project=project)
            attachment.save()

            todo_order += 1
    translation.deactivate()


def get_key_from_values_list(dictionary, value):
    """Suppose dict is {1:[1,2,3]} find key of 3."""
    for key, values in dictionary.items():
        if value in values:
            return key
