import copy

from django.contrib import admin
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import path
from django.utils import translation

from issues.forms import CustomerAdminImportForm, CustomerCSVGenerateForm, CustomerForm
from issues.models import Issue, Product, ToDo, Customer


class IssueAdmin(admin.ModelAdmin):
    list_display = ("title", "product", "project", "get_user", "created")
    search_fields = ("title", "description", "user__username", "network__name")
    raw_id_fields = ("network",)

    def get_user(self, obj):
        return obj.user.get_full_name()


class ToDoAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "get_user", "created")
    search_fields = ("title", "description", "user__username", "network__name")
    raw_id_fields = ("network",)
    list_filter = (
        "network",
        "status",
    )

    def get_user(self, obj):
        return obj.user.get_full_name()

    class Meta:
        model = ToDo
        exclude = ("tags",)


class CustomerAdmin(admin.ModelAdmin):
    raw_id_fields = ("network", "user")
    list_display = [
        "user",
        "assignee",
        "title",
        "description",
        "network",
        "status",
        "priority",
        "customer_type",
        "deal_type",
        "deal_size",
    ]

    fieldsets = (
        (
            "Basic",
            {
                "fields": [
                    "user",
                    "assignee",
                    "title",
                    "description",
                    "network",
                    "channel",
                    "status",
                    "priority",
                ]
            },
        ),
        (
            "Privacy",
            {"fields": ["content_privacy", "custom_privacy"]},
        ),  # project, product
        (
            "Others",
            {
                "fields": [
                    "mentioned_users",
                    "elapsed_time",
                    "development_time",
                    "open_date",
                    "in_progress_date",
                    "fix_date",
                    "closed_date",
                    "deal_size",
                    "currency",
                    "sales_channel",
                    "deal_type",
                    "customer_type",
                    # one_off, , due_time estimated_time, tags, share_url
                ]
            },
        ),
    )

    def get_urls(self):
        urls = super(CustomerAdmin, self).get_urls()

        bulk_upload_url = [
            path(
                "upload/",
                self.admin_site.admin_view(self.bulk_user_upload),
                name="bulk-user-upload",
            ),
            path(
                "generate-csv/",
                self.admin_site.admin_view(self.generate_csv),
                name="generate-csv",
            ),
            # path('get-roles/', self.admin_site.admin_view(self.get_network_roles),
            #      name='get-network-roles'),
            # path('get-channels/', self.admin_site.admin_view(self.get_network_channels),
            #      name='get-network-channels')
        ]
        return bulk_upload_url + urls

    def generate_csv(self, request):
        from networks.models import Network
        import csv

        form = CustomerCSVGenerateForm()
        context = {"form": form}
        if request.method == "POST":
            form = CustomerCSVGenerateForm(request.POST)
            if form.is_valid():
                network = request.POST["network"]
                # {'csrfmiddlewaretoken': ['9iPrQT5XdTLKWlHCsdlOUKq72Takm6onRgWrO9sKbi3qQhSe5VTl2X6WAEKFZLZ9'],
                #  'network': ['f1f72d60-33d7-448d-b3a0-8df514895727'],
                #  'product': ['af94c031-382e-4b62-9171-cffd9620c131'], 'customer_type': ['1'], 'deal_type': ['1'],
                #  'deal_size': ['2'], 'currency': ['INR'], 'go': ['Generate csv']}
                products = ",".join(request.POST.getlist("product", []))
                customer_type = request.POST["customer_type"]
                customer_status = request.POST.get("customer_status")
                deal_type = request.POST.get("deal_type")
                deal_size = request.POST.get("deal_size")
                currency = request.POST.get("currency")
                network_obj = Network.objects.get(uid=network)
                filename = f'{network_obj.name.replace(" ","_")}_customers.csv'
                response = HttpResponse(content_type="text/csv")
                response["Content-Disposition"] = (
                    'attachment; filename="' + filename + '"'
                )

                writer = csv.writer(response, dialect="excel")
                data = {
                    "title": "title",
                    "description": "description",
                    "assignee": "9012345780",
                    "priority": "P1",
                    "products": products,
                    "status": customer_status,
                    "customer_type": customer_type,
                    "deal_type": deal_type,
                    "deal_size": deal_size,
                    "currency": currency,
                    "contact_number": "contact_number",
                    "contact_name": "contact_name",
                    "contact_email": "contact_email@example.com",
                }
                writer.writerow(list(data.keys()))
                writer.writerow(list(data.values()))
                return response
            else:
                context = {"form": form}
        return render(request, "admin/generate_customer_csv.html", context)

    def bulk_user_upload(self, request):
        from django.http import HttpResponse
        from networks.models import Network

        if request.method == "POST":
            form = CustomerAdminImportForm(request.POST, request.FILES)
            context = {"form": form}
            if form.is_valid():
                import csv
                from codecs import iterdecode

                # records = csv.reader(request.FILES['csv_file'])
                csv_file = form.cleaned_data["csv_file"]
                csv_file.open()
                # records = csv.DictReader(EncodedFile(csv_file, 'utf-8'))
                records = csv.DictReader(iterdecode(csv_file, "utf-8"))
                file_name = csv_file.name
                file_name = file_name.split("__")[-1]
                added_customers = 0
                failed_customers = 0
                message = ""
                for line in [line for line in records if "".join(line.values())]:
                    message += f'\nCreating customer {line.get("title")}'
                    try:
                        line.update(
                            {
                                # 'user': request.user,
                                "priority": line.get("priority", "").lower(),
                                "assigned_user": line.get("assignee"),
                                "network": form.cleaned_data.get("network")
                                # 'customer_type': customer_type,
                                # 'deal_type': deal_type,
                            }
                        )
                        customer_form = CustomerForm(line)
                        if customer_form.is_valid():
                            customer = customer_form.save()
                            customer.user = request.user
                            customer.save()
                            message += f'\nCreated customer {line.get("title")}'
                            # customer_form.instance.save()
                            added_customers += 1
                        else:
                            for key in customer_form.errors:
                                message += (
                                    f"\n {key}: {customer_form.errors.get('key')}"
                                )
                            print(customer_form.errors)
                            message += (
                                f'\nError in Creating customer {line.get("title")}'
                            )
                            failed_customers += 1
                    except Exception as e:
                        message += str(e)
                        message += f'\nError in Creating customer {line.get("title")}'

                from django.template import loader
                import time

                date_string = time.strftime("%Y-%m-%d-%H-%M-%S")

                response = HttpResponse(content_type="text/plain")
                response["Content-Disposition"] = (
                    "attachment; filename=bulkuser-" + date_string + ".log"
                )
                t = loader.get_template("admin/bulk_customer_upload_success.txt")

                c = {
                    "added_customer_count": added_customers,
                    "failed_customers": failed_customers,
                    "message": message,
                }
                response.write(t.render(c))
                return response
            else:
                return render(request, "admin/bulk_customer_upload.html", context)
        else:
            form = CustomerAdminImportForm()
            context = {"form": form}
            return render(request, "admin/bulk_customer_upload.html", context)


class ProductAdmin(admin.ModelAdmin):
    list_display = ("name",)


admin.site.register(Issue, IssueAdmin)
admin.site.register(Product, ProductAdmin)
admin.site.register(ToDo, ToDoAdmin)
admin.site.register(Customer, CustomerAdmin)
