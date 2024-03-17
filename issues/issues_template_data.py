from datetime import datetime, timedelta

from django.utils import translation
from django.utils.text import slugify
from django.utils.translation import ugettext as _
from folders.models import ToDoList, Folder
from generic.models import Section, SectionAttachments
from issues.models import Project, ToDo
from networks.models import Member

# from django_replicated.decorators import use_master

# WELCOME_TASKS_KEY = 0
# START_END_DAY_KEY = 1
# TEAMS_KEY = 2
# TASKS_KEY = 3
# PROJECTS_SECTION_KEY = 4
# COLLECTIONS_SECTION_KEY = 5
# FINAL_TASKS_SECTION_KEY = 6
# BASIC_ADMIN_KEY = 7
# USER_PROVISIONING_KEY = 8
# PRODUCT_MANAGEMENT_KEY = 9
# CUSTOMER_MANAGEMENT_KEY = 10
# WELCOME_TASKS_KEY = 0
# ADVANCED_TASKS_KEY = 1
# ADMIN_TASKS_KEY = 2
#
#
# #  USER TASKS BEGINS
# # WELCOME_TASKS_SECTION_OLD = [
# #     _("Check out all pages on the web."),
# #     _("Download the mobile app."),
# #     _("Checkout the mobile app."),
# #     _("Check out the resources section."),
# #     _("Update your profile image."),
# #     _("Update your role definition"),
# #     _("Invite your coworkers."),
# #
# # ]
# # START_END_DAY_SECTION = [
# #     _("Watch video for Start & End Day in resources."),
# #     _("Start your day."),
# #     _("End your day."),
# #
# # ]
# # TEAMS_SECTION = [
# #     _("Watch teams video in resources."),
# #     _("Check out teams page."),
# #     _("Create your first team"),
# #     _("Post your first message to your team."),
# #
# # ]
# # TASKS_SECTION = [
# #     _("Watch tasks video in resources."),
# #     _("Add your first task."),
# #     _("Assign a task to your teammate in your team."),
# #     _("Close your task"),
# # ]
# # PROJECTS_SECTION = [
# #     _("Watch projects video in resources."),
# #     _("Create a project for your team."),
# #     _("Create a task inside the project."),
# #     _("Check out project views."),
# #     _("Delete your test project when done."),
# # ]
# # COLLECTIONS_SECTION = [
# #     _("Check out the Collections video in resources"),
# #     _("Create your first collection for your team."),
# #     _("Add some photos to your collection."),
# #     _("Archive your test collection if not needed."),
# # ]
# # FINAL_TASKS_SECTION = [
# #     _("Connect your Zoom Account."),
# #     _("Schedule a zoom conference with your team in the app."),
# #     _("Share something into the app as a task."),
# #     _("Check out Performance table."),
# # ]
#
#
# #  USER TASKS ENDS
# #  USER TASKS UPDATED
# WELCOME_TASKS_SECTION_0 = [
#     _("Download the mobile app."),
#     _("Check out the resources section."),
# ]
#
# WELCOME_TASKS_SECTION_1 = [
#     _("Create your first team"),
#     _("Post your first message to your team."),
#     _("Add your first task."),
#     _("Start your day from home page."),
#     _("End your day from home page."),
#
# ]
# WELCOME_TASKS_SECTION = WELCOME_TASKS_SECTION_0 + WELCOME_TASKS_SECTION_1
# ADVANCED_TASKS_3 = [
#     _("Create a project for your team."),
#     _("Create a task inside the project."),
# ]
# ADVANCED_TASKS_5 = [
#     _("Create your first collection for your team."),
#     _("Connect your Zoom Account."),
#     _("Check out Performance table."),
# ]
# ADVANCED_TASKS_SECTION = ADVANCED_TASKS_3 + ADVANCED_TASKS_5
# #  USER TASKS UPDATED ENDS
# #  ADMIN TASKS BEGINS
# # BASIC_ADMIN_SECTION = [
# #     _("Check out Admin videos in resources."),
# #     _("Add company logo in Basic section."),
# #     _("Update timezone information."),
# #     _("Check out other features in Basic admin."),
# #     _("Check out Advanced Admin videos in resources."),
# #     _("Check out other features in Advanced section"),
# # ]
# # USER_PROVISIONING_SECTION = [
# #     _("Watch video for G suite video in resources."),
# #     _("Watch video for Active Directory in resources."),
# #     _("Follow the instructions on the screen."),
# #     _("Complete user invitation to your workspace."),
# # ]
# # PRODUCT_MANAGEMENT_SECTION = [
# #     _("Watch video for products in resources."),
# #     _("Create product teams."),
# #     _("Create products for the right teams."),
# #     _("Create your first product requirement"),
# # ]
# # CUSTOMER_MANAGEMENT_SECTION = [
# #     _("Watch video for customers in resources."),
# #     _("Adjust visibility settings for customers."),
# #     _("Add your first customer into the system."),
# #     _("Open board view from web app."),
# #     _("Drag and drop customer."),
# #
# # ]
# ADMIN_TASKS_0 = [
#     _("Check out Admin videos in resources."),
#     _("Check out Basic admin features."),
#
# ]
# ADMIN_TASKS_1 = [
#     _("Learn how to do user provisioning.")
#
# ]
# ADMIN_TASKS_3 = [
#     _("Create products and product teams."),
#
# ]
# ADMIN_TASKS_7 = [
#     _("Adjust visibility settings for customers."),
#
# ]
# ADMIN_TASKS_SECTION = ADMIN_TASKS_0 + ADMIN_TASKS_1 + ADMIN_TASKS_3 + ADMIN_TASKS_7
# #  ADMIN TASKS ENDS
# CUSTOMER_SECTIONS_LIST = [WELCOME_TASKS_KEY, ADVANCED_TASKS_KEY]
# ADMIN_SECTIONS_LIST = CUSTOMER_SECTIONS_LIST + [ADMIN_TASKS_KEY]
#
# TASK_DUE_DAYS = {
#     0: [WELCOME_TASKS_SECTION_0, ADMIN_TASKS_0],
#     1: [WELCOME_TASKS_SECTION_1, ADMIN_TASKS_1],
#     2: [],
#     3: [ADVANCED_TASKS_3, ADMIN_TASKS_3],
#     4: [],
#     5: [ADVANCED_TASKS_5, ADVANCED_TASKS_5],
#     6: [],
#     7: [ADMIN_TASKS_7],
#     8: [],
# }
# # SECTION_TITLES = {
# #     WELCOME_TASKS_KEY: _("Welcome Tasks"),
# #     START_END_DAY_KEY: _("Start and End Day"),
# #     TEAMS_KEY: _("Teams"),
# #     TASKS_KEY: _("Tasks"),
# #     PROJECTS_SECTION_KEY: _("Projects"),
# #     COLLECTIONS_SECTION_KEY: _("Collections"),
# #     FINAL_TASKS_SECTION_KEY: _("Final Tasks"),
# #     BASIC_ADMIN_KEY: _("Basic Admin"),
# #     USER_PROVISIONING_KEY: _("User Provisioning"),
# #     PRODUCT_MANAGEMENT_KEY: _("Product Management"),
# #     CUSTOMER_MANAGEMENT_KEY: _("Customer Management:")
# # }
# # SECTION_MAPS = {
# #     WELCOME_TASKS_KEY: WELCOME_TASKS_SECTION,
# #     START_END_DAY_KEY: START_END_DAY_SECTION,
# #     TEAMS_KEY: TEAMS_SECTION,
# #     TASKS_KEY: TASKS_SECTION,
# #     PROJECTS_SECTION_KEY: PROJECTS_SECTION,
# #     COLLECTIONS_SECTION_KEY: COLLECTIONS_SECTION,
# #     FINAL_TASKS_SECTION_KEY: FINAL_TASKS_SECTION,
# #     BASIC_ADMIN_KEY: BASIC_ADMIN_SECTION,
# #     USER_PROVISIONING_KEY: USER_PROVISIONING_SECTION,
# #     PRODUCT_MANAGEMENT_KEY: PRODUCT_MANAGEMENT_SECTION,
# #     CUSTOMER_MANAGEMENT_KEY: CUSTOMER_MANAGEMENT_SECTION
# # }
# SECTION_TITLES = {
#     WELCOME_TASKS_KEY: _("Welcome Tasks"),
#     ADVANCED_TASKS_KEY: _("Advanced Tasks"),
#     ADMIN_TASKS_KEY: _("Admin Tasks"),
# }
# SECTION_MAPS = {
#     WELCOME_TASKS_KEY: WELCOME_TASKS_SECTION_0 + WELCOME_TASKS_SECTION_1,
#     ADVANCED_TASKS_KEY: ADVANCED_TASKS_3 + ADVANCED_TASKS_5,
#     ADMIN_TASKS_KEY: ADMIN_TASKS_0 + ADMIN_TASKS_1 + ADMIN_TASKS_3 + ADMIN_TASKS_7,
# }
# PROJECT_TITLE = "Learning PeerBie Project"
# TRANSLATED_PROJ_TITLE = _('Learning PeerBie Project')
#
#
# # @use_master
# def create_sample_project_tasks_member(member_uid):
#     """Create preset tasks for member."""
#     member = Member.objects.get(pk=member_uid)
#     user = member.user
#     todo_list = ToDoList.objects.filter(uid=member.todolist_id).first()
#     if not todo_list:
#         todo_list = Folder.objects.get_or_create(
#             name=_('My Todo List'), network=member.network,
#             status_post=False,
#             repeat_cycle=Folder.RepeatCycles.DAILY.value,
#             user=member.user, collaboration=False, visible=False,
#             issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
#     network = member.network
#     translation.activate(user.profile.language.code)
#     start_date = datetime.now()
#     end_date = start_date + timedelta(days=30)
#     slug = slugify(PROJECT_TITLE)
#     if Project.objects.filter(slug=slug, network=network, user=user).exists():
#         print("Template exits.")
#         return
#     project = Project(name=_(PROJECT_TITLE), slug=slug)
#     project.start_date = start_date
#     project.end_date = end_date
#     project.network = network
#     project.user = user
#     project.save()
#     project.custom_privacy = [user.id]
#     project.visible_users.add(user)
#     project.save()
#     # Create Sections
#     order = 0
#     for section_key in CUSTOMER_SECTIONS_LIST:
#
#         name = SECTION_TITLES[section_key]
#         slug = slugify(name)
#         section = Section(user=user, name=_(name), slug=slug, network=network)
#         # section.todo = todo
#         section.project = project
#         section.order = order
#         order += 1
#
#         section.save()
#         todo_order = 0
#         for todo_name in SECTION_MAPS[section_key]:
#             due_days = get_key_from_values_list(TASK_DUE_DAYS, section_key)
#             todo = ToDo(title=_(todo_name), type=ToDo.Types.TODO.value,
#                         network=network,
#                         order=todo_order, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
#                         status=ToDo.Status.OPEN.value, priority=ToDo.PriorityType.NONE.value,
#                         user=network.admin or user, assignee=user
#                         )
#             todo.one_off = start_date + timedelta(days=due_days)
#             todo.custom_privacy = [user.id]
#             todo.save()
#             todo.visible_users.add(user)
#             todo.save()
#             if todo_list:
#                 todo_list.todo_set.add(todo)
#                 todo_list.save()
#             attachment = SectionAttachments(
#                 network=network, section=section, todo=todo,
#                 order=todo_order, project=project)
#             attachment.save()
#
#             todo_order += 1
#
#     translation.deactivate()


# @use_master
# def create_sample_project_tasks_admin(member_uid):
#     """Create preset tasks for admin."""
#
#     member = Member.objects.get(pk=member_uid)
#     user = member.user
#     todo_list = ToDoList.objects.filter(uid=member.todolist_id).first()
#     if not todo_list:
#         todo_list = Folder.objects.get_or_create(
#             name=_('My Todo List'), network=member.network,
#             status_post=False,
#             repeat_cycle=Folder.RepeatCycles.DAILY.value,
#             user=member.user, collaboration=False, visible=False,
#             issue_collection=True, collection_type=Folder.CollectionTypes.TODOLIST.value)[0]
#     network = member.network
#     translation.activate(user.profile.language.code)
#     start_date = datetime.now()
#     end_date = start_date + timedelta(days=30)
#     slug = slugify(PROJECT_TITLE)
#     if Project.objects.filter(slug=slug, network=network, user=user).exists():
#         print("Template exits.")
#         return
#     project = Project(name=_(PROJECT_TITLE), slug=slug)
#     project.start_date = start_date
#     project.end_date = end_date
#     project.network = network
#     project.user = user
#     project.save()
#     project.custom_privacy = [user.id]
#     project.visible_users.add(user)
#     project.save()
#     # Create Sections
#     order = 0
#     sections = CUSTOMER_SECTIONS_LIST + ADMIN_SECTIONS_LIST
#     for section_key in sections:
#
#         name = SECTION_TITLES[section_key]
#         slug = slugify(name)
#         section = Section(user=user, name=_(name), slug=slug, network=network)
#         # section.todo = todo
#         section.project = project
#         section.order = order
#         order += 1
#
#         section.save()
#         todo_order = 0
#         for todo_name in SECTION_MAPS[section_key]:
#             due_days = get_key_from_values_list(TASK_DUE_DAYS, section_key)
#             todo = ToDo(title=_(todo_name), type=ToDo.Types.TODO.value,
#                         network=network,
#                         order=todo_order, repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
#                         status=ToDo.Status.OPEN.value, priority=ToDo.PriorityType.NONE.value,
#                         user=network.admin or user, assignee=user
#                         )
#             todo.one_off = start_date + timedelta(days=due_days)
#             todo.custom_privacy = [user.id]
#             todo.save()
#             todo.visible_users.add(user)
#             todo.save()
#             if todo_list:
#                 todo_list.todo_set.add(todo)
#                 todo_list.save()
#             attachment = SectionAttachments(
#                 network=network, section=section, todo=todo,
#                 order=todo_order, project=project)
#             attachment.save()
#
#             todo_order += 1
#     translation.deactivate()


def get_key_from_values_list(dictionary, value):
    """Suppose dict is {1:[1,2,3]} find key of 3."""
    for key, values in dictionary.items():
        if value in values:
            return key


class DefaultTodoHelper:
    WELCOME_TASKS_KEY = 0
    ADVANCED_TASKS_KEY = 1
    ADMIN_TASKS_KEY = 2
    #  USER TASKS UPDATED
    WELCOME_TASKS_SECTION_0 = [
        _("Download the mobile app."),
        _("Check out the resources section."),
    ]

    WELCOME_TASKS_SECTION_1 = [
        _("Create your first team"),
        _("Post your first message to your team."),
        _("Add your first task."),
        _("Start your day from home page."),
        _("End your day from home page."),
    ]
    WELCOME_TASKS_SECTION = WELCOME_TASKS_SECTION_0 + WELCOME_TASKS_SECTION_1
    ADVANCED_TASKS_3 = [
        _("Create a project for your team."),
        _("Create a task inside the project."),
    ]
    ADVANCED_TASKS_5 = [
        _("Create your first collection for your team."),
        _("Connect your Zoom Account."),
        _("Check out Performance table."),
    ]
    ADVANCED_TASKS_SECTION = ADVANCED_TASKS_3 + ADVANCED_TASKS_5
    #  USER TASKS UPDATED ENDS
    #  ADMIN TASKS BEGINS
    ADMIN_TASKS_0 = [
        _("Check out Admin videos in resources."),
        _("Check out Basic admin features."),
    ]
    ADMIN_TASKS_1 = [_("Learn how to do user provisioning.")]
    ADMIN_TASKS_3 = [
        _("Create products and product teams."),
    ]
    ADMIN_TASKS_7 = [
        _("Adjust visibility settings for customers."),
    ]
    ADMIN_TASKS_SECTION = ADMIN_TASKS_0 + ADMIN_TASKS_1 + ADMIN_TASKS_3 + ADMIN_TASKS_7
    #  ADMIN TASKS ENDS
    CUSTOMER_SECTIONS_LIST = [WELCOME_TASKS_KEY, ADVANCED_TASKS_KEY]
    ADMIN_SECTIONS_LIST = CUSTOMER_SECTIONS_LIST + [ADMIN_TASKS_KEY]

    TASK_DUE_DAYS = {
        0: WELCOME_TASKS_SECTION_0 + ADMIN_TASKS_0,
        1: WELCOME_TASKS_SECTION_1 + ADMIN_TASKS_1,
        2: [],
        3: ADVANCED_TASKS_3 + ADMIN_TASKS_3,
        4: [],
        5: ADVANCED_TASKS_5 + ADVANCED_TASKS_5,
        6: [],
        7: ADMIN_TASKS_7,
        8: [],
    }
    SECTION_TITLES = {
        WELCOME_TASKS_KEY: _("Welcome Tasks"),
        ADVANCED_TASKS_KEY: _("Advanced Tasks"),
        ADMIN_TASKS_KEY: _("Admin Tasks"),
    }
    SECTION_MAPS = {
        WELCOME_TASKS_KEY: WELCOME_TASKS_SECTION_0 + WELCOME_TASKS_SECTION_1,
        ADVANCED_TASKS_KEY: ADVANCED_TASKS_3 + ADVANCED_TASKS_5,
        ADMIN_TASKS_KEY: ADMIN_TASKS_0 + ADMIN_TASKS_1 + ADMIN_TASKS_3 + ADMIN_TASKS_7,
    }
    PROJECT_TITLE = "Learning PeerBie Project"
    TRANSLATED_PROJ_TITLE = _("Learning PeerBie Project")

    member = None
    is_admin = False
    user = None
    network = None
    counter = 0
    todo_list = None
    start_date = None
    end_date = None
    proj_slug = slugify(PROJECT_TITLE)
    SECTIONS_LIST = []

    def __init__(self, member_uid, is_admin=False):

        self.member = Member.objects.get(pk=member_uid)
        self.user = self.member.user
        self.is_admin = is_admin
        self.network = self.member.network
        self.SECTIONS_LIST = self.CUSTOMER_SECTIONS_LIST
        if self.is_admin:
            self.SECTIONS_LIST = self.ADMIN_SECTIONS_LIST
        todo_list = ToDoList.objects.filter(uid=self.member.todolist_id).first()
        self.start_date = datetime.now() + timedelta(
            days=self.get_next_working_offset(0)
        )
        self.end_date = self.start_date + timedelta(days=30)
        if not todo_list:
            todo_list = Folder.objects.get_or_create(
                name=_("My Todo List"),
                network=self.network,
                status_post=False,
                repeat_cycle=Folder.RepeatCycles.DAILY.value,
                user=self.user,
                collaboration=False,
                visible=False,
                issue_collection=True,
                collection_type=Folder.CollectionTypes.TODOLIST.value,
            )[0]
        self.todo_list = todo_list

    # @use_master
    def create_sample_project_tasks(self):
        """Create preset tasks for member."""
        translation.activate(self.user.profile.language.code)
        if Project.objects.filter(
            slug=self.proj_slug, network=self.network, user=self.user
        ).exists():
            print("Template exits.")
            return
        project = Project(name=_(self.PROJECT_TITLE), slug=self.proj_slug)
        project.start_date = self.start_date
        project.end_date = self.end_date
        project.network = self.network
        project.user = self.user
        project.save()
        project.custom_privacy = [self.user.id]
        project.visible_users = [self.user.id]
        project.save()
        # Create Sections
        order = 0
        for section_key in self.SECTIONS_LIST:

            name = self.SECTION_TITLES[section_key]
            slug = slugify(name)
            section = Section(
                user=self.user, name=_(name), slug=slug, network=self.network
            )
            # section.todo = todo
            section.project = project
            section.order = order
            order += 1

            section.save()
            todo_order = 0
            for todo_name in self.SECTION_MAPS[section_key]:
                due_days = get_key_from_values_list(self.TASK_DUE_DAYS, todo_name)
                one_off = self.get_next_working_offset(due_days)
                todo = ToDo(
                    title=_(todo_name),
                    type=ToDo.Types.TODO.value,
                    network=self.network,
                    order=todo_order,
                    repeat_cycle=ToDo.RepeatCycles.ONE_OFF.value,
                    status=ToDo.Status.OPEN.value,
                    priority=ToDo.PriorityType.NONE.value,
                    user=self.network.admin or self.user,
                    assignee=self.user,
                    project=project,
                )
                todo.one_off = self.start_date + timedelta(days=one_off)
                todo.custom_privacy = [self.user.id]
                todo.save()
                todo.visible_users = [self.user.id]
                todo.save()
                if self.todo_list:
                    self.todo_list.todo_set.add(todo)
                    self.todo_list.save()
                attachment = SectionAttachments(
                    network=self.network,
                    section=section,
                    todo=todo,
                    order=todo_order,
                    project=project,
                )
                attachment.save()

                todo_order += 1

        translation.deactivate()

    def get_next_working_offset(self, due_days):
        try:
            for i in range(6):
                d = self.start_date + timedelta(days=due_days + i)
                if self.member.check_working_day(d):
                    return due_days + i
        except:
            pass
        return due_days