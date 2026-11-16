"""Pseudonymization rules. Every name below is invented for the test; none is a real party."""

import pytest

from naib.ingest.pseudonymize import (
    leak_scan,
    name_residue,
    pseudonymize,
    pseudonymize_paragraphs,
)


@pytest.mark.unit
def test_organisation_name_is_replaced_everywhere() -> None:
    text = (
        "أقامت شركة الواحة الزرقاء المحدودة دعواها.\n"
        "وقد قدمت شركة الواحة الزرقاء المحدودة مذكرة ختامية."
    )

    result = pseudonymize(text)

    assert "الواحة" not in result.text
    assert result.text.count("شركة [أ]") == 2
    assert result.replacements["org"] == 2


@pytest.mark.unit
def test_two_organisations_get_different_stable_placeholders() -> None:
    text = (
        "تعاقدت شركة الواحة الزرقاء مع مؤسسة النخلة الذهبية، ثم أخلّت مؤسسة النخلة الذهبية بالعقد."
    )

    result = pseudonymize(text).text

    assert "شركة [أ]" in result
    assert result.count("مؤسسة [ب]") == 2


@pytest.mark.unit
@pytest.mark.parametrize(
    "phrase",
    [
        "شركة ذات مسؤولية محدودة",
        "شركة مضاربة بين الطرفين",
        "شركة المدعى عليها",
        "الشركة محل الدعوى",
    ],
)
def test_generic_company_phrases_are_not_names(phrase: str) -> None:
    assert pseudonymize(phrase).text == phrase


@pytest.mark.unit
def test_person_after_role_and_slash_is_replaced() -> None:
    text = (
        "حضر وكيل المدعي/ طارق بن ماجد العتيبي بموجب الوكالة، ثم قرر طارق بن ماجد العتيبي الاكتفاء."
    )

    result = pseudonymize(text).text

    assert "طارق" not in result and "العتيبي" not in result
    assert result.count("شخص [أ]") == 2


@pytest.mark.unit
def test_standalone_name_line_is_replaced_and_learned() -> None:
    paragraphs = ["زيدان هلال الشمراني", "مدعى عليه", "وطلب إلزام زيدان هلال الشمراني بالسداد."]

    cleaned, _ = pseudonymize_paragraphs(paragraphs)

    assert cleaned[0] == "شخص [أ]"
    assert cleaned[1] == "مدعى عليه"
    assert "زيدان" not in cleaned[2]


@pytest.mark.unit
def test_gazetteer_finds_name_inside_running_text() -> None:
    result = pseudonymize("إلزام محمد عبدالعزيز الحارثي، هوية وطنية (...) بأن يدفع المبلغ.").text

    assert "محمد" not in result and "الحارثي" not in result


@pytest.mark.unit
def test_spelling_variants_of_one_name_get_one_placeholder() -> None:
    text = "المدعي/ محمد عبداللطيف الجهني حضر. وأقر محمد عبد اللطيف الجهني بالمبلغ."

    result = pseudonymize(text).text

    assert result.count("شخص [أ]") == 2 and "الجهني" not in result


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    [
        "استنادا علي المادة الثلاثين من النظام",  # علي as a misspelling of على
        "وصلى الله وسلم على نبينا محمد وعلى آله وصحبه",
        "حسن النية مفترض في المعاملات",
        "تبين أن حصة الشريك في رأس المال النصف",
    ],
)
def test_ordinary_words_that_look_like_names_are_untouched(sentence: str) -> None:
    assert pseudonymize(sentence).text == sentence


@pytest.mark.unit
def test_dangling_name_parts_after_a_placeholder_are_removed() -> None:
    result = pseudonymize("حضر المدعى عليه/ سعود بن نايف بن مشعل القحطاني وأقر.").text

    assert "القحطاني" not in result and "نايف" not in result


@pytest.mark.unit
def test_direct_identifiers_are_removed() -> None:
    text = (
        "رقم الهوية 1234567890 والإقامة 2345678901\n"
        "الجوال 0551234567 أو +966551234567\n"
        "الآيبان SA0380000000608010167519\n"
        "البريد person@example.com\n"
        "سجل تجاري رقم 4030123456"
    )

    result = pseudonymize(text)

    assert leak_scan(result.text) == []
    for token in ("1234567890", "2345678901", "0551234567", "SA03", "person@", "4030123456"):
        assert token not in result.text
    assert result.replacements["national_id"] == 2
    assert result.replacements["phone"] == 2


@pytest.mark.unit
def test_case_numbers_and_amounts_survive() -> None:
    text = "القضية رقم 4470124771 لعام 1444 هـ بمبلغ (500.000) ريال والوكالة رقم 423973206"

    assert pseudonymize(text).text == text


@pytest.mark.unit
def test_leak_scan_reports_what_is_left() -> None:
    assert leak_scan("اتصل على 0551234567") == ["phone:0551234567"]
    assert leak_scan("نص نظيف") == []


@pytest.mark.unit
def test_placeholders_restart_for_each_judgment() -> None:
    first = pseudonymize("أقامت شركة الواحة الزرقاء دعواها.").text
    second = pseudonymize("أقامت شركة القمة البيضاء دعواها.").text

    # The same placeholder in two judgments does not link two real parties.
    assert first == second == "أقامت شركة [أ] دعواها."


@pytest.mark.unit
def test_name_residue_measures_remaining_candidates() -> None:
    assert name_residue("حضر خالد بن فيصل الجلسة") == ["خالد بن فيصل"]
    assert name_residue(pseudonymize("حضر خالد بن فيصل الجلسة").text) == []


@pytest.mark.unit
def test_name_after_any_word_and_slash_is_replaced() -> None:
    # Judgments introduce people with many role words; the slash is the signal.
    text = "عقد المشتري/ زيدان هلال الشمراني وسندات لأمر الخاصة به، وعقد البائع/ فهد سالم وسندات."

    result = pseudonymize(text).text

    assert "زيدان" not in result and "الشمراني" not in result and "فهد سالم" not in result
    assert "وسندات لأمر الخاصة به" in result  # the words after the name survive


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    ["بتاريخ 1/ 12 /2021 م", "و/أو أي طرف آخر", "رقم الفاتورة/ العقد المبرم بين الطرفين"],
)
def test_slash_without_a_name_is_left_alone(sentence: str) -> None:
    assert pseudonymize(sentence).text == sentence


@pytest.mark.unit
def test_strip_identifiers_keeps_names_and_removes_numbers() -> None:
    from naib.ingest.pseudonymize import strip_identifiers

    assert strip_identifiers("اتصل بخالد على 0551234567") == "اتصل بخالد على [هاتف محذوف]"


@pytest.mark.unit
def test_name_before_an_identity_marker_is_replaced() -> None:
    text = "حكمت الدائرة بإلزام زيدان بن هلال فرحان الشمراني هوية وطنية رقم: (...) أن يدفع المبلغ."

    result = pseudonymize(text).text

    assert "زيدان" not in result and "فرحان" not in result and "الشمراني" not in result
    assert result.startswith("حكمت الدائرة بإلزام شخص [أ]")


@pytest.mark.unit
def test_name_on_the_line_after_a_party_label_is_replaced() -> None:
    paragraphs = [
        "المدعي:",
        "علي ملفي علي خضراء",
        "المدعى عليه:",
        "شركة الواحة الزرقاء",
        "وقد حضر علي ملفي علي خضراء.",
    ]

    cleaned, _ = pseudonymize_paragraphs(paragraphs)

    assert cleaned[:4] == ["المدعي:", "شخص [أ]", "المدعى عليه:", "شركة [أ]"]
    assert "ملفي" not in cleaned[4]


@pytest.mark.unit
def test_the_preposition_ala_is_not_the_name_ali() -> None:
    text = "المدعي/ علي بن سالم الزهراني اعترض على الحكم وعلى التقرير."

    result = pseudonymize(text).text

    assert result == "المدعي/ شخص [أ] اعترض على الحكم وعلى التقرير."
