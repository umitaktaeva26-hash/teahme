
from django import forms
from django.core.exceptions import ValidationError

from .models import Flashcard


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


class FlashcardForm(forms.ModelForm):
    class Meta:
        model = Flashcard
        fields = ["question", "answer", "source_quote"]

        labels = {
            "question": "Вопрос",
            "answer": "Ответ",
            "source_quote": "Цитата из конспекта",
        }

        widgets = {
            "question": forms.TextInput(attrs={
                "placeholder": "Введите вопрос",
            }),
            "answer": forms.Textarea(attrs={
                "rows": 5,
                "placeholder": "Введите правильный ответ",
            }),
            "source_quote": forms.Textarea(attrs={
                "rows": 4,
                "placeholder": "Вставьте точную цитату из конспекта",
            }),
        }

    def clean_source_quote(self):
        quote = self.cleaned_data["source_quote"]

        # Нормализуем переводы строк.
        quote = quote.replace("\r\n", "\n").replace("\r", "\n")

        # Получаем исходный текст конспекта.
        source_text = self.instance.source.text
        source_text = source_text.replace("\r\n", "\n").replace("\r", "\n")

        # Проверяем точное наличие цитаты в конспекте.
        if quote not in source_text:
            raise ValidationError(
                "Этой цитаты нет в исходном конспекте. "
                "Скопируйте точное предложение из текста конспекта."
            )

        return quote
