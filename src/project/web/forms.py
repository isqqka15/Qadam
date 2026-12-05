from django import forms

from project.route import PLACE_VISIT_MINUTES


class RouteForm(forms.Form):
    places = forms.MultipleChoiceField(
        choices=[(name, name) for name in PLACE_VISIT_MINUTES],
        required=False,
    )
    limit_minutes = forms.IntegerField(
        label="Сколько у вас минут?",
        min_value=1,
        initial=50,
        error_messages={"min_value": "Введите число минут больше нуля."},
    )

    def clean_places(self):
        places = self.cleaned_data["places"]
        if len(places) != len(set(places)):
            raise forms.ValidationError(
                "Каждую площадку можно выбрать только один раз."
            )
        return places
