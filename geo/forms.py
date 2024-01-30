from django import forms
from geo.models import City


class CityForm(forms.ModelForm):
    latitude = forms.DecimalField(required=False)
    longitude = forms.DecimalField(required=False)

    class Meta:
        model = City
        fields = ["name", "name_en"]

    def __init__(self, *args, **kwargs):
        """Documentation for ."""
        super(CityForm, self).__init__(*args, **kwargs)
        for field in self.fields:
            self.fields[field].widget.attrs.update({"class": "form-control"})

    def clean(self):
        latitude = self.cleaned_data.get("latitude")
        longitude = self.cleaned_data.get("longitude")
        if latitude or longitude:
            if not latitude:
                self.add_error("latitude", "Both latitude & longitude must be filled")
            elif not longitude:
                self.add_error("longitude", "Both latitude & longitude must be filled")
        return super(CityForm, self).clean()
