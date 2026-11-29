from django import forms


class AmazonConnectionForm(forms.Form):
    client_id = forms.CharField(max_length=300, label="Credential ID", widget=forms.PasswordInput(render_value=False))
    client_secret = forms.CharField(max_length=500, label="Credential Secret", widget=forms.PasswordInput(render_value=False))
    partner_tag = forms.CharField(max_length=80, label="Partner Tag / Tracking ID")
    marketplace = forms.ChoiceField(
        label="Loja Amazon",
        choices=[("www.amazon.com.br", "Amazon Brasil")],
        initial="www.amazon.com.br",
    )

    def clean_partner_tag(self):
        value = self.cleaned_data["partner_tag"].strip()
        if any(char.isspace() for char in value):
            raise forms.ValidationError("O Partner Tag não pode conter espaços.")
        return value
