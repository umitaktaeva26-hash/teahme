
from django.conf import settings
from django.db import DatabaseError, transaction
from django.http import HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import render, redirect, get_object_or_404

from .forms import SourceForm, FlashcardForm
from .demo import DEMO_TITLE, DEMO_TEXT
from .models import Source, Flashcard
from .services import generate_cards, GenerationError


def home(request):
    mode = settings.TEACHME_MODE

    form = SourceForm(initial={
        "title": DEMO_TITLE,
        "text": DEMO_TEXT,
    })

    if request.method == "POST":
        form = SourceForm(request.POST)

        if form.is_valid():
            title = form.cleaned_data["title"]
            text = form.cleaned_data["text"]

            try:
                cards = generate_cards(text)

            except GenerationError as exc:
                form.add_error(None, str(exc))

            else:
                try:
                    with transaction.atomic():
                        source = Source.objects.create(
                            title=title,
                            text=text,
                            generation_mode=mode,
                        )

                        for position, card in enumerate(cards, 1):
                            Flashcard.objects.create(
                                source=source,
                                position=position,
                                question=card["question"],
                                answer=card["answer"],
                                source_quote=card["source_quote"],
                            )

                except DatabaseError:
                    form.add_error(
                        None,
                        "Не удалось сохранить конспект. Попробуйте ещё раз."
                    )

                else:
                    return redirect("source_detail", pk=source.pk)

    sources = Source.objects.order_by("-created_at", "-id")

    return render(request, "study/home.html", {
        "form": form,
        "mode": mode.upper(),
        "sources": sources,
    })


def source_detail(request, pk):
    source = get_object_or_404(Source, pk=pk)

    # Все карточки только текущего конспекта.
    all_cards = source.cards.all()

    # Общие счётчики считаются до применения фильтра.
    total_count = all_cards.count()
    verified_count = all_cards.filter(is_verified=True).count()
    pending_count = total_count - verified_count

    # Получаем выбранный фильтр из адресной строки.
    selected_filter = request.GET.get("filter", "all")

    # Если передано неизвестное значение, показываем все карточки.
    if selected_filter not in ("all", "pending", "verified"):
        selected_filter = "all"

    # Фильтруем карточки только для отображения.
    if selected_filter == "pending":
        cards = all_cards.filter(is_verified=False)
    elif selected_filter == "verified":
        cards = all_cards.filter(is_verified=True)
    else:
        cards = all_cards

    return render(request, "study/source_detail.html", {
        "source": source,
        "cards": cards,
        "total_count": total_count,
        "verified_count": verified_count,
        "pending_count": pending_count,
        "selected_filter": selected_filter,
    })


def card_edit(request, pk):
    card = get_object_or_404(Flashcard, pk=pk)

    if request.method == "POST":
        form = FlashcardForm(request.POST, instance=card)

        if form.is_valid():
            card = form.save(commit=False)

            # После успешного редактирования нужна повторная проверка.
            card.is_verified = False
            card.save()

            return redirect("source_detail", pk=card.source_id)

    else:
        form = FlashcardForm(instance=card)

    return render(request, "study/card_form.html", {
        "form": form,
        "card": card,
        "source": card.source,
    })


def card_delete(request, pk):
    card = get_object_or_404(Flashcard, pk=pk)

    # Сохраняем ID конспекта до удаления карточки.
    source_id = card.source_id

    if request.method == "POST":
        card.delete()
        return redirect("source_detail", pk=source_id)

    # GET только показывает страницу подтверждения.
    return render(request, "study/card_confirm_delete.html", {
        "card": card,
        "source": card.source,
    })


def card_review(request, pk):
    # Разрешаем менять статус только через POST.
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])

    card = get_object_or_404(Flashcard, pk=pk)

    action = request.POST.get("action")

    # При неизвестном действии ничего не сохраняем.
    if action not in ("verify", "reset"):
        return HttpResponseBadRequest("Неизвестное действие.")

    if action == "verify":
        card.is_verified = True
    elif action == "reset":
        card.is_verified = False

    card.save(update_fields=["is_verified"])

    return redirect("source_detail", pk=card.source_id)
