"""Curated Syrian voice-actor prompt deck covering 6 dialect clusters and core toponyms."""

from __future__ import annotations

from typing import List, Optional

from audio.corpus.schema import DialectGroup, PromptItem

_CORE_PROMPTS: tuple[PromptItem, ...] = (
    PromptItem(
        prompt_id="msa_damascus_umayyad",
        dialect_group=DialectGroup.MSA,
        category="heritage_narration",
        text_ar="يُعدّ الجامع الأموي الكبير في قلب دمشق القديمة من أروع معالم العمارة الإسلامية في العالم.",
        target_toponyms=["دمشق"],
    ),
    PromptItem(
        prompt_id="msa_bosra_vs_palmyra",
        dialect_group=DialectGroup.MSA,
        category="toponym_precision",
        text_ar="انطلقنا من مسرح بصرى الشام الروماني المبني من البازلت الأسود ثم توجهنا إلى تدمر الأثرية.",
        target_toponyms=["بصرى الشام", "تدمر"],
        difficulty="hard",
    ),
    PromptItem(
        prompt_id="msa_labbaik_complaint",
        dialect_group=DialectGroup.MSA,
        category="complaint_service",
        text_ar="للشكاوى السياحية الرسمية تواصل مع مركز لبيك على الرقم 011137 واحتفظ بصورة الفاتورة.",
        target_toponyms=[],
    ),
    PromptItem(
        prompt_id="dam_souq_walk",
        dialect_group=DialectGroup.DAMASCENE,
        category="dialect_navigation",
        text_ar="هلق إذا بدك تروح عالحميدية وتاكل بوظة بكداش وبعدين تمرّ عالقيمرية وباب توما، المشوار كله مشي.",
        target_toponyms=["الحميدية", "بكداش", "القيمرية", "باب توما"],
    ),
    PromptItem(
        prompt_id="dam_maaloula_daytrip",
        dialect_group=DialectGroup.DAMASCENE,
        category="dialect_itinerary",
        text_ar="بكرة الصبح خلينا نطلع ع معلولا وصيدنايا ونرجع قبل الغروب، الطريق جبل وحلو كتير.",
        target_toponyms=["معلولا", "صيدنايا"],
    ),
    PromptItem(
        prompt_id="ale_citadel_greeting",
        dialect_group=DialectGroup.ALEPPINE,
        category="dialect_heritage",
        text_ar="يا خيو إذا نزلت ع حلب لا تنسى تطلع ع القلعة وتمشي بالسوق المسقوف وتدوق المامونية.",
        target_toponyms=["حلب", "المامونية"],
    ),
    PromptItem(
        prompt_id="ale_dead_cities",
        dialect_group=DialectGroup.ALEPPINE,
        category="toponym_precision",
        text_ar="طريقنا ع المدن المنسية وسرجيلا وقلعة سمعان بده دليل محلي ولبس مريح للمشي.",
        target_toponyms=["المدن المنسية", "سرجيلا", "قلعة سمعان"],
        difficulty="hard",
    ),
    PromptItem(
        prompt_id="coa_ugarit_arwad",
        dialect_group=DialectGroup.COASTAL,
        category="dialect_coast",
        text_ar="اليوم منروح ع أوغاريت شمال اللاذقية، وبكرة مننزل ع طرطوس ومنقطع بالقارب لجزيرة أرواد.",
        target_toponyms=["أوغاريت", "اللاذقية", "طرطوس", "أرواد"],
        difficulty="hard",
    ),
    PromptItem(
        prompt_id="coa_slenfeh_kassab",
        dialect_group=DialectGroup.COASTAL,
        category="dialect_nature",
        text_ar="الجو بصلنفة وكسب ومشتى الحلو بجنن بالصيف، مثالي للتخييم والمشي بالغابات.",
        target_toponyms=["صلنفة", "كسب", "مشتى الحلو"],
    ),
    PromptItem(
        prompt_id="cen_hama_apamea",
        dialect_group=DialectGroup.CENTRAL,
        category="dialect_heritage",
        text_ar="من حمص بتوصل ع نواعير حماة بخمسة وأربعين دقيقة وبعدها بتكمل ع أفاميا وشارع الأعمدة الحلزونية.",
        target_toponyms=["حمص", "حماة", "أفاميا"],
        difficulty="hard",
    ),
    PromptItem(
        prompt_id="sou_suwayda_bosra",
        dialect_group=DialectGroup.SOUTHERN,
        category="dialect_heritage",
        text_ar="بدنا بيت ضيافة بالسويداء قريب من شهبا وقنوات وبعدها نكمل ع بصرى الشام بدرعا.",
        target_toponyms=["السويداء", "شهبا", "قنوات", "بصرى الشام", "درعا"],
    ),
    PromptItem(
        prompt_id="eas_deir_mari",
        dialect_group=DialectGroup.EASTERN,
        category="toponym_precision",
        text_ar="عالضفة الشرقية من دير الزور فيك توصل لموقع ماري ودور أوروبوس عالفرات.",
        target_toponyms=["دير الزور", "ماري", "دور أوروبوس"],
        difficulty="hard",
    ),
)


def get_prompt_deck(dialect_group: Optional[DialectGroup] = None) -> List[PromptItem]:
    """Return the curated Syrian voice-actor prompt deck, optionally filtered by dialect."""
    if dialect_group is None:
        return list(_CORE_PROMPTS)
    return [p for p in _CORE_PROMPTS if p.dialect_group == dialect_group]
