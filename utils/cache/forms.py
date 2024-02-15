from django import forms


class CacheInvalidationForm(forms.Form):
    app = forms.CharField(max_length=30)
    model = forms.CharField(max_length=35)
    pk = forms.CharField(max_length=32)
