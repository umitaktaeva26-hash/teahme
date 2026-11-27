
from django import forms


class SourceForm(forms.Form):
    title = forms.CharField(
        label="Тема",
        max_length=120,
        required=True,
        strip=True,
    )

    text = forms.CharField(
        label="Конспект",
        min_length=80,
        max_length=12000,
        required=True,
        strip=True,
        widget=forms.Textarea,
    )

    def clean_text(self):
        text = self.cleaned_data["text"]
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        return text
