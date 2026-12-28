#!/usr/bin/env python3
"""Build canonical, verified Syria Tourism entity registry (data/registry/syria_entities.json)."""

import json
from pathlib import Path

REGISTRY = {
    "version": "1.0.0",
    "country": {
        "name_ar": "سوريا",
        "official_name_ar": "الجمهورية العربية السورية",
        "name_en": "Syria",
        "governorate_count": 14,
        "unesco_inscribed_count": 6,
        "currency_ar": "الليرة السورية",
        "currency_code": "SYP",
        "calling_code": "+963",
    },
    "governorates": [
        {
            "id": "damascus",
            "name_ar": "دمشق",
            "aliases_ar": ["الشام", "دمشق القديمة"],
            "name_en": "Damascus",
            "region": "جنوب غرب سوريا",
            "dialect_cluster": "damascene",
            "capital_ar": "دمشق",
            "capital_en": "Damascus",
            "sub_areas_ar": [
                "دمشق القديمة", "باب توما", "باب شرقي", "القيمرية", "الشاغور",
                "الميدان", "ساروجة", "الصالحية", "المهاجرين", "أبو رمانة",
                "المالكي", "الشعلان", "المزة", "كفرسوسة", "الربوة", "جبل قاسيون"
            ],
            "summary_ar": "عاصمة سوريا وإحدى أقدم المدن المأهولة باستمرار في العالم، تشتهر بالجامع الأموي، سوق الحميدية، البيوت الدمشقية العريقة، وجبل قاسيون.",
            "summary_en": "Capital of Syria and one of the oldest continuously inhabited cities in the world, renowned for the Umayyad Mosque, Al-Hamidiyah Souq, traditional courtyard houses, and Mount Qasioun.",
        },
        {
            "id": "rif_dimashq",
            "name_ar": "ريف دمشق",
            "aliases_ar": ["غوطة دمشق", "القلمون"],
            "name_en": "Rif Dimashq",
            "region": "جنوب غرب سوريا",
            "dialect_cluster": "damascene",
            "capital_ar": "دوما",
            "capital_en": "Douma",
            "sub_areas_ar": [
                "معلولا", "صيدنايا", "بلودان", "الزبداني", "مضايا", "بقين",
                "سرغايا", "النبك", "يبرود", "دير عطية", "التل", "قطنا", "داريا", "دوما", "جرمانا", "قدسيا"
            ],
            "summary_ar": "تحيط بدمشق وتضم مصايف جبلية شهيرة مثل بلودان والزبداني، وبلدات تراثية فريدة كمعلولا التي ما زالت تتحدث الآرامية الغربية، وصيدنايا ودير مار موسى الحبشي في القلمون.",
            "summary_en": "Surrounds Damascus and includes mountain resorts like Bloudan and Zabadani, plus historic heritage towns like Maaloula (Western Aramaic speaking), Saidnaya, and Deir Mar Musa in Qalamoun.",
        },
        {
            "id": "aleppo",
            "name_ar": "حلب",
            "aliases_ar": ["الشهباء", "حلب الشهباء"],
            "name_en": "Aleppo",
            "region": "شمال سوريا",
            "dialect_cluster": "aleppian",
            "capital_ar": "حلب",
            "capital_en": "Aleppo",
            "sub_areas_ar": [
                "حلب القديمة", "الجديدة", "العزيزية", "السبيل", "الفرقان", "الشهباء",
                "قلعة سمعان", "دارة عزة", "عفرين", "أعزاز", "الباب", "منبج", "جرابلس", "السفيرة"
            ],
            "summary_ar": "ثاني أكبر مدن سوريا وعاصمتها الثقافية والمطبخية التاريخية، تشتهر بقلعة حلب، الأسواق المسقوفة، الخانات، الجامع الأموي الكبير، صابون الغار الحلبي، والمطبخ الحلبي العريق.",
            "summary_en": "Syria's historic northern metropolis and culinary capital, famed for the Citadel of Aleppo, covered souqs, khans, Great Mosque, Aleppo laurel soap, and rich cuisine.",
        },
        {
            "id": "homs",
            "name_ar": "حمص",
            "aliases_ar": ["ابن الوليد", "العادية"],
            "name_en": "Homs",
            "region": "وسط سوريا",
            "dialect_cluster": "central",
            "capital_ar": "حمص",
            "capital_en": "Homs",
            "sub_areas_ar": [
                "تدمر", "قلعة الحصن", "وادي النضارى", "مرمريتا", "الحواش",
                "المشتاية", "الرستن", "تلكلخ", "القصير", "صدد", "السخنة", "قصر الحير الشرقي", "قصر الحير الغربي", "قطينة"
            ],
            "summary_ar": "أكبر محافظات سوريا مساحةً، تقع في وسط البلاد وتجمع بين واحة تدمر الأثرية في البادية وقلعة الحصن ووادي النضارى الأخضر وبحيرة قطينة وجامع خالد بن الوليد.",
            "summary_en": "Syria's largest governorate by area in central Syria, spanning the Palmyra desert oasis, Crac des Chevaliers fortress, lush Wadi al-Nadara, Lake Qattinah, and Khalid ibn al-Walid Mosque.",
        },
        {
            "id": "hama",
            "name_ar": "حماة",
            "aliases_ar": ["أبي الفداء", "مدينة النواعير"],
            "name_en": "Hama",
            "region": "وسط سوريا",
            "dialect_cluster": "central",
            "capital_ar": "حماة",
            "capital_en": "Hama",
            "sub_areas_ar": [
                "مصياف", "وادي العيون", "أبو قبيس", "سلمية", "أفاميا",
                "قلعة المضيق", "محردة", "السقيلبية", "سهل الغاب", "شيزر", "قصر ابن وردان"
            ],
            "summary_ar": "تقع على نهر العاصي وتشتهر بنواعير حماة التاريخية، ومدينة أفاميا الأثرية ذات الشارع المستقيم المعمد، وقلعة مصياف، وقلعة شيزر، وطبيعة وادي العيون وسهل الغاب.",
            "summary_en": "Situated on the Orontes River, renowned for the historic Norias of Hama, ancient Apamea's grand colonnade, Masyaf and Shaizar castles, Wadi al-Uyoun, and the Ghab Plain.",
        },
        {
            "id": "latakia",
            "name_ar": "اللاذقية",
            "aliases_ar": ["عروس الساحل"],
            "name_en": "Latakia",
            "region": "الساحل السوري (شمال غرب)",
            "dialect_cluster": "coastal",
            "capital_ar": "اللاذقية",
            "capital_en": "Latakia",
            "sub_areas_ar": [
                "أوغاريت", "رأس شمرا", "صلنفة", "كسب", "السمرا", "أم الطيور",
                "وادي قنديل", "رأس البسيط", "مشقيتا", "قلعة صلاح الدين", "جبلة",
                "القرداحة", "الحفة", "غابات الفرلق", "الشاطئ الأزرق"
            ],
            "summary_ar": "أبرز مدن الساحل السوري على المتوسط، تجمع بين الشواطئ والجبال الصنوبرية في كسب وصلنفة ومشقيتا، ومملكة أوغاريت (مهد الأبجدية)، وقلعة صلاح الدين الأثرية.",
            "summary_en": "Major Mediterranean coastal city blending beaches and pine mountains in Kassab, Slenfeh, and Mashqita with ancient Ugarit (cradle of the alphabet) and Qal'at Salah El-Din.",
        },
        {
            "id": "tartus",
            "name_ar": "طرطوس",
            "aliases_ar": ["أنطرادوس"],
            "name_en": "Tartus",
            "region": "الساحل السوري (غرب)",
            "dialect_cluster": "coastal",
            "capital_ar": "طرطوس",
            "capital_en": "Tartus",
            "sub_areas_ar": [
                "جزيرة أرواد", "عمريت", "صافيتا", "مشتى الحلو", "الكفرون",
                "دريكيش", "القدموس", "بانياس", "قلعة المرقب", "قلعة الكهف", "قلعة الخوابي", "برج صافيتا"
            ],
            "summary_ar": "محافظة ساحلية جبلية تضم جزيرة أرواد المأهولة الوحيدة في سوريا، وآثار عمريت الفينيقية، وكاتدرائية طرطوس، وقلعة المرقب، ومصايف مشتى الحلو وصافيتا ودريكيش والكفرون.",
            "summary_en": "Coastal and mountain governorate home to Arwad (Syria's only inhabited island), Phoenician Amrit, Tartus Cathedral, Al-Marqab Castle, and resorts like Mashta al-Helu, Safita, and Dreikish.",
        },
        {
            "id": "idlib",
            "name_ar": "إدلب",
            "aliases_ar": ["إدلب الخضراء"],
            "name_en": "Idlib",
            "region": "شمال غرب سوريا",
            "dialect_cluster": "aleppian",
            "capital_ar": "إدلب",
            "capital_en": "Idlib",
            "sub_areas_ar": [
                "إيبلا", "تل مرديخ", "سرجيلا", "البارة", "قلب لوزة",
                "معرة النعمان", "حارم", "جسر الشغور", "أريحا", "جبل الزاوية", "دركوش"
            ],
            "summary_ar": "تشتهر ببساتين الزيتون وتضم كنوزًا أثرية كبرى مثل مملكة إيبلا (تل مرديخ)، والعديد من القرى الأثرية في شمال سوريا (المدن المنسية) كسرجيلا والبارة وكنيسة قلب لوزة، ومتحف فسيفساء معرة النعمان.",
            "summary_en": "Known for olive groves and major archaeological treasures including Bronze Age Ebla (Tell Mardikh), Dead Cities like Serjilla, Al-Bara, and Qalb Lozeh, and Ma'arrat al-Nu'man Mosaic Museum.",
        },
        {
            "id": "daraa",
            "name_ar": "درعا",
            "aliases_ar": ["حوران", "سهل حوران"],
            "name_en": "Daraa",
            "region": "جنوب سوريا",
            "dialect_cluster": "southern",
            "capital_ar": "درعا",
            "capital_en": "Daraa",
            "sub_areas_ar": [
                "بصرى الشام", "إزرع", "نوى", "تل شهاب", "زيزون", "طفس", "الصنمين", "الشيخ مسكين"
            ],
            "summary_ar": "قلب سهل حوران جنوب سوريا، تضم مدينة بصرى الشام الأثرية (يونسكو) بمسرحها الروماني البازلتي الفريد، وكنيسة القديس جاورجيوس في إزرع، وشلالات تل شهاب وزيزون.",
            "summary_en": "Heart of the Hauran plain in southern Syria, home to UNESCO-listed Bosra with its basalt Roman theatre, St. George Church in Izraa, and Tell Shihab waterfalls.",
        },
        {
            "id": "as_suwayda",
            "name_ar": "السويداء",
            "aliases_ar": ["جبل العرب", "جبل حوران"],
            "name_en": "As-Suwayda",
            "region": "جنوب سوريا",
            "dialect_cluster": "southern",
            "capital_ar": "السويداء",
            "capital_en": "As-Suwayda",
            "sub_areas_ar": [
                "شهبا", "قنوات", "صلخد", "سيع", "شقا", "عتيل", "الكفر", "ظهر الجبل"
            ],
            "summary_ar": "تقع في مرتفعات جبل العرب البازلتية وتشتهر بالكروم والتفاح، ومدنها الرومانية البازلتية مثل شهبا (مسقط رأس الإمبراطور فيليب العربي) وقنوات وقلعة صلخد ومعبد سيع ومتحف السويداء للفسيفساء.",
            "summary_en": "Located in the basalt highlands of Jabal al-Arab, known for vineyards, Roman basalt cities Shahba (birthplace of Emperor Philip the Arab) and Qanawat, Salkhad Citadel, and mosaic museum.",
        },
        {
            "id": "quneitra",
            "name_ar": "القنيطرة",
            "aliases_ar": ["الجولان"],
            "name_en": "Quneitra",
            "region": "جنوب غرب سوريا",
            "dialect_cluster": "southern",
            "capital_ar": "مدينة السلام (البعث سابقاً)",
            "capital_en": "Quneitra",
            "sub_areas_ar": ["خان أرنبة", "حضر", "جباثا الخشب", "جبل الشيخ"],
            "summary_ar": "تقع في هضبة الجولان جنوب غرب سوريا قرب سفوح جبل الشيخ ومحمية جباثا الخشب الحراجية.",
            "summary_en": "Located in southwestern Syria on the Golan plateau near Mount Hermon foothills and Jubata al-Khashab forest.",
        },
        {
            "id": "deir_ez_zor",
            "name_ar": "دير الزور",
            "aliases_ar": ["الدير", "وادي الفرات"],
            "name_en": "Deir ez-Zor",
            "region": "شرق سوريا",
            "dialect_cluster": "eastern",
            "capital_ar": "دير الزور",
            "capital_en": "Deir ez-Zor",
            "sub_areas_ar": [
                "ماري (تل الحريري)", "دورا أوروبوس (الصالحية)", "قلعة الرحبة",
                "حلبية وزلبية", "الميادين", "البوكمال", "الجسر المعلق"
            ],
            "summary_ar": "عروس الفرات في شرق سوريا، تضم آثار مملكة ماري (تل الحريري) ودورا أوروبوس وقلعة الرحبة وموقعي حلبية وزلبية الأثريين، وتشتهر بالجسر المعلق التاريخي على الفرات والمطبخ الفراتي.",
            "summary_en": "Located along the Euphrates in eastern Syria, featuring ancient Mari (Tell Hariri), Dura-Europos, Al-Rahba Castle, Halabiye and Zalabiye ruins, and Euphrates cuisine.",
        },
        {
            "id": "raqqa",
            "name_ar": "الرقة",
            "aliases_ar": ["الرافقة"],
            "name_en": "Raqqa",
            "region": "شمال وسط سوريا (الفرات)",
            "dialect_cluster": "eastern",
            "capital_ar": "الرقة",
            "capital_en": "Raqqa",
            "sub_areas_ar": [
                "قلعة جعبر", "الرصافة (سرجيوبوليس)", "باب بغداد", "قصر البنات", "بحيرة الفرات (الأسد)", "الطبقة"
            ],
            "summary_ar": "مدينة عباسية تاريخية على نهر الفرات كانت مقرًا للخليفة هارون الرشيد، تضم باب بغداد وأسوار الرافقة وقصر البنات، وبجوارها قلعة جعبر على بحيرة الفرات ومدينة الرصافة الأثرية.",
            "summary_en": "Historic Abbasid city on the Euphrates once favored by Caliph Harun al-Rashid, featuring Baghdad Gate, Qasr al-Banat, Qal'at Ja'bar on Lake Euphrates, and ancient Resafa.",
        },
        {
            "id": "al_hasakah",
            "name_ar": "الحسكة",
            "aliases_ar": ["الجزيرة السورية"],
            "name_en": "Al-Hasakah",
            "region": "شمال شرق سوريا (الجزيرة)",
            "dialect_cluster": "eastern",
            "capital_ar": "الحسكة",
            "capital_en": "Al-Hasakah",
            "sub_areas_ar": [
                "القامشلي", "رأس العين", "تل حلف", "تل براك", "تل موزان (أوركيش)", "تل ليلان", "المالكية", "نهر الخابور"
            ],
            "summary_ar": "محافظة الجزيرة السورية شمال شرق البلاد، غنية بالتلال الأثرية لحضارات ما بين النهرين مثل تل حلف وتل براك وتل موزان (أوركيش الحورية)، وتتميز بتنوعها الثقافي في القامشلي والحسكة.",
            "summary_en": "Northeastern Jazira governorate rich in ancient Mesopotamian archaeological tells including Tell Halaf, Tell Brak, and Tell Mozan (Hurrian Urkesh), and culturally diverse Qamishli.",
        },
    ],
    "unesco_inscribed": [
        {
            "id": "unesco_damascus",
            "name_ar": "مدينة دمشق القديمة",
            "name_en": "Ancient City of Damascus",
            "year": 1979,
            "governorate_id": "damascus",
            "city_ar": "دمشق",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["الجامع الأموي الكبير", "قلعة دمشق", "سوق الحميدية", "قصر العظم", "الشارع المستقيم", "خان أسعد باشا", "البيمارستان النوري", "الكنيسة المريمية", "كنيسة حنانيا", "باب شرقي وباب توما"],
            "fact_ar": "أُدرجت مدينة دمشق القديمة على قائمة التراث العالمي لليونسكو عام 1979 كأول موقع سوري، وتعود جذورها إلى الألفية الثالثة قبل الميلاد.",
            "fact_en": "The Ancient City of Damascus was Syria's first UNESCO World Heritage Site, inscribed in 1979, with origins dating back to the 3rd millennium BCE.",
        },
        {
            "id": "unesco_bosra",
            "name_ar": "مدينة بصرى القديمة (بصرى الشام)",
            "name_en": "Ancient City of Bosra",
            "year": 1980,
            "governorate_id": "daraa",
            "city_ar": "بصرى الشام",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["المسرح الروماني البازلتي (القرن الثاني الميلادي)", "قلعة بصرى الأيوبية", "الجامع العمري", "دير الراهب بحيرا", "الكاتدرائية البيزنطية"],
            "fact_ar": "تقع بصرى الشام في محافظة درعا (سهل حوران جنوب سوريا)، وأُدرجت في اليونسكو عام 1980 وتضم أحد أفضل المسارح الرومانية المحفوظة في العالم والمبني من الحجر البازلتي الأسود.",
            "fact_en": "Located in Daraa Governorate in southern Syria (not Basra, Iraq), Bosra was inscribed in 1980 and preserves one of the world's best-intact 2nd-century Roman basalt theatres.",
        },
        {
            "id": "unesco_palmyra",
            "name_ar": "موقع تدمر الأثري",
            "name_en": "Site of Palmyra",
            "year": 1980,
            "governorate_id": "homs",
            "city_ar": "تدمر",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["الشارع المستقيم المعمد", "المسرح الروماني", "المدافن البرجية", "قلعة فخر الدين المعني الثاني", "الواحة والنبع الكبريتي", "معبد بل (دُمّر عام 2015)", "قوس النصر (دُمّر عام 2015)"],
            "fact_ar": "تقع تدمر في البادية السورية ضمن محافظة حمص، وأُدرجت في اليونسكو عام 1980؛ كانت واحة ومملكة تجارية كبرى بلغت ذروتها في عهد الملكة زنوبيا، وتعرضت أجزاء منها لأضرار جسيمة خلال النزاع مع جهود توثيق وترميم مستمرة.",
            "fact_en": "Located in the Syrian Desert in Homs Governorate (distinct from Petra in Jordan), Palmyra was inscribed in 1980; famous for Queen Zenobia and its colonnaded street, parts suffered severe conflict damage with ongoing documentation and restoration.",
        },
        {
            "id": "unesco_aleppo",
            "name_ar": "مدينة حلب القديمة",
            "name_en": "Ancient City of Aleppo",
            "year": 1986,
            "governorate_id": "aleppo",
            "city_ar": "حلب",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["قلعة حلب", "الجامع الأموي الكبير بحلب", "الأسواق المسقوفة (سوق المدينة)", "خان الوزير", "خان الجمرك", "البيمارستان الأرغوني", "حي الجديدة التاريخي"],
            "fact_ar": "أُدرجت مدينة حلب القديمة في اليونسكو عام 1986 وتتمحور حول قلعتها المهيبة وأسواقها المسقوفة التاريخية وخاناتها، وقد شهدت مشاريع ترميم تدريجية لأسواقها وقلعتها بعد أضرار النزاع وزلزال 2023.",
            "fact_en": "Inscribed in 1986, the Ancient City of Aleppo centers on its monumental citadel, covered souqs, and historic khans, with ongoing phased restoration after conflict and 2023 earthquake damage.",
        },
        {
            "id": "unesco_crac_saladin",
            "name_ar": "قلعة الحصن وقلعة صلاح الدين",
            "name_en": "Crac des Chevaliers and Qal'at Salah El-Din",
            "year": 2006,
            "governorate_id": "homs_and_latakia",
            "city_ar": "الحصن (حمص) والحفة (اللاذقية)",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["قلعة الحصن في ريف حمص الغربي (قرب وادي النضارى)", "قلعة صلاح الدين الأيوبي في ريف اللاذقية (منطقة الحفة)"],
            "fact_ar": "موقع مشترك أُدرج في اليونسكو عام 2006 يضم قلعة الحصن في محافظة حمص وقلعة صلاح الدين في محافظة اللاذقية، وهما من أعظم القلاع الحربية من العصور الوسطى.",
            "fact_en": "A joint serial site inscribed in 2006 combining Crac des Chevaliers in Homs Governorate and Qal'at Salah El-Din in Latakia Governorate (distinct from Cairo's Saladin Citadel).",
        },
        {
            "id": "unesco_dead_cities",
            "name_ar": "القرى الأثرية في شمال سوريا (المدن المنسية)",
            "name_en": "Ancient Villages of Northern Syria (Dead Cities)",
            "year": 2011,
            "governorate_id": "aleppo_and_idlib",
            "city_ar": "ريف حلب الغربي ومحافظة إدلب",
            "status": "inscribed",
            "in_danger_since": 2013,
            "highlights_ar": ["قلعة وكنيسة القديس سمعان العمودي", "سرجيلا", "البارة", "كنيسة قلب لوزة", "خراب شمس", "براد"],
            "fact_ar": "تضم نحو 40 قرية أثرية موزعة على ثمانية منتزهات بين محافظتي حلب وإدلب تعود للقرون الأولى إلى السابع الميلادي، وأُدرجت في اليونسكو عام 2011.",
            "fact_en": "Around 40 ancient limestone villages across eight parks in Aleppo and Idlib governorates (1st–7th centuries CE), inscribed in 2011.",
        },
    ],
    "unesco_tentative_not_inscribed": [
        {"name_ar": "نواعير حماة", "name_en": "Norias of Hama", "governorate_id": "hama", "city_ar": "حماة", "note_ar": "مدرجة على القائمة المؤقتة لليونسكو (1999) وليست ضمن المواقع الستة المسجلة رسميًا بعد."},
        {"name_ar": "أوغاريت (رأس شمرا)", "name_en": "Ugarit (Tell Shamra)", "governorate_id": "latakia", "city_ar": "اللاذقية", "note_ar": "مهد أول أبجدية مسمارية في التاريخ؛ مدرجة على القائمة المؤقتة لليونسكو وليست من المواقع الستة المسجلة رسميًا."},
        {"name_ar": "إيبلا (تل مرديخ)", "name_en": "Ebla (Tell Mardikh)", "governorate_id": "idlib", "city_ar": "ريف إدلب", "note_ar": "مملكة أثرية كبرى اشتهرت بأرشيف الألواح المسمارية؛ على القائمة المؤقتة لليونسكو وليست مسجلة رسميًا بعد."},
        {"name_ar": "أفاميا (قلعة المضيق)", "name_en": "Apamea (Afamia)", "governorate_id": "hama", "city_ar": "قلعة المضيق، حماة", "note_ar": "تشتهر بأطول شارع معمد قديم في العالم؛ على القائمة المؤقتة لليونسكو وليست ضمن المواقع الستة المسجلة رسميًا."},
        {"name_ar": "معلولا", "name_en": "Maaloula", "governorate_id": "rif_dimashq", "city_ar": "معلولا، ريف دمشق", "note_ar": "بلدة جبلية فريدة ما زال أهلها يتحدثون الآرامية الغربية وتضم ديري مار تقلا ومار سركيس؛ على القائمة المؤقتة لليونسكو."},
        {"name_ar": "جزيرة أرواد", "name_en": "Arwad Island", "governorate_id": "tartus", "city_ar": "أرواد، طرطوس", "note_ar": "الجزيرة المأهولة الوحيدة في سوريا ذات الجذور الفينيقية؛ على القائمة المؤقتة لليونسكو وليست مسجلة رسميًا بعد."},
        {"name_ar": "ماري (تل الحريري)", "name_en": "Mari (Tell Hariri)", "governorate_id": "deir_ez_zor", "city_ar": "البوكمال، دير الزور", "note_ar": "مملكة قديمة على الفرات؛ على القائمة المؤقتة لليونسكو."},
        {"name_ar": "دورا أوروبوس (الصالحية)", "name_en": "Dura-Europos", "governorate_id": "deir_ez_zor", "city_ar": "الصالحية، دير الزور", "note_ar": "مدينة أثرية متعددة الثقافات على الفرات تُعرف ببومبي الصحراء؛ على القائمة المؤقتة لليونسكو."},
        {"name_ar": "قصر الحير الشرقي", "name_en": "Qasr al-Hayr al-Sharqi", "governorate_id": "homs", "city_ar": "البادية (ريف حمص الشرقي)", "note_ar": "قصر أموي صحراوي بناه الخليفة هشام بن عبد الملك؛ على القائمة المؤقتة لليونسكو."},
        {"name_ar": "الرقة – الرافقة: المدينة العباسية", "name_en": "Raqqa-Rafiqa: The Abbasid City", "governorate_id": "raqqa", "city_ar": "الرقة", "note_ar": "تضم أسوار الرافقة وباب بغداد؛ على القائمة المؤقتة لليونسكو."},
        {"name_ar": "طرطوس: المدينة القديمة وكاتدرائية سيدة طرطوس", "name_en": "Tartus: Historic Walled City & Cathedral", "governorate_id": "tartus", "city_ar": "طرطوس", "note_ar": "تضم كاتدرائية طرطوس التي تحولت لاحقًا إلى متحف المدينة؛ على القائمة المؤقتة لليونسكو."},
    ],
    "landmarks": [
        # Damascus
        {"name_ar": "الجامع الأموي الكبير", "name_en": "Umayyad Mosque", "city_ar": "دمشق القديمة", "governorate_id": "damascus", "category": "heritage_religious", "fact_ar": "بُني بين عامي 705 و715م في عهد الخليفة الأموي الوليد بن عبد الملك في قلب دمشق القديمة، ويضم ضريح النبي يحيى (يوحنا المعمدان) وفسيفساء أموية فريدة."},
        {"name_ar": "سوق الحميدية", "name_en": "Al-Hamidiyah Souq", "city_ar": "دمشق القديمة", "governorate_id": "damascus", "category": "souq", "fact_ar": "أشهر الأسواق المسقوفة في دمشق القديمة، يمتد نحو 600 متر من قلعة دمشق حتى بوابة معبد جوبيتر والجامع الأموي، ويشتهر بالحرف التقليدية وبوظة بكداش."},
        {"name_ar": "قصر العظم", "name_en": "Azm Palace", "city_ar": "دمشق القديمة", "governorate_id": "damascus", "category": "museum_palace", "fact_ar": "تحفة العمارة الدمشقية العثمانية بناه أسعد باشا العظم عام 1749م بالحجر الأبلق والبحرات والياسمين، ويضم اليوم متحف التقاليد الشعبية."},
        {"name_ar": "جبل قاسيون", "name_en": "Mount Qasioun", "city_ar": "دمشق", "governorate_id": "damascus", "category": "nature_viewpoint", "fact_ar": "الجبل المطل مباشرة على مدينة دمشق، يشتهر بإطلالته الليلية البانورامية ومقاهيه ومغارة الدم."},
        {"name_ar": "التكية السليمانية", "name_en": "Sulaymaniyah Takiyya", "city_ar": "دمشق", "governorate_id": "damascus", "category": "heritage_craft", "fact_ar": "مجمع عثماني صممه المعمار سنان في القرن السادس عشر على ضفة نهر بردى، ويضم اليوم سوق المهن اليدوية للحرف الدمشقية مثل البروكار والموزاييك والزجاج المنفوخ."},
        {"name_ar": "خان أسعد باشا", "name_en": "Khan As'ad Pasha", "city_ar": "دمشق القديمة (البزورية)", "governorate_id": "damascus", "category": "heritage", "fact_ar": "أكبر خانات دمشق القديمة، بُني عام 1752م في سوق البزورية بقباب تسع وحجر أبلق مميز."},
        {"name_ar": "البيمارستان النوري", "name_en": "Nur al-Din Bimaristan", "city_ar": "دمشق القديمة (حي الحريقة)", "governorate_id": "damascus", "category": "museum", "fact_ar": "مستشفى ومدرسة طبية تاريخية أنشأها نور الدين زنكي عام 1154م، ويضم متحف الطب والعلوم عند العرب."},
        {"name_ar": "المتحف الوطني بدمشق", "name_en": "National Museum of Damascus", "city_ar": "دمشق", "governorate_id": "damascus", "category": "museum", "fact_ar": "أهم متاحف سوريا، يضم واجهة قصر الحير الغربي وأبجدية أوغاريت وآثار ماري وتدمر ودورا أوروبوس."},
        {"name_ar": "كنيسة حنانيا", "name_en": "Chapel of Saint Ananias", "city_ar": "باب شرقي، دمشق القديمة", "governorate_id": "damascus", "category": "heritage_religious", "fact_ar": "كنيسة تاريخية تحت مستوى الأرض في حي باب شرقي بدمشق القديمة، تُعد من أقدم مواقع العبادة المسيحية المرتبطة ببولس الرسول."},
        {"name_ar": "ضريح صلاح الدين الأيوبي", "name_en": "Mausoleum of Saladin", "city_ar": "دمشق القديمة (العمارة)", "governorate_id": "damascus", "category": "heritage", "fact_ar": "يقع شمال الجامع الأموي في دمشق القديمة ضمن المدرسة العزيزية، ويضم ضريح القائد صلاح الدين الأيوبي."},
        {"name_ar": "سوق مدحت باشا والشارع المستقيم", "name_en": "Souq Midhat Pasha & Straight Street", "city_ar": "دمشق القديمة", "governorate_id": "damascus", "category": "souq", "fact_ar": "يمتد من باب الجابية غربًا إلى باب شرقي شرقًا على محور الشارع الروماني المستقيم التاريخي."},
        {"name_ar": "حي باب توما وباب شرقي", "name_en": "Bab Touma & Bab Sharqi", "city_ar": "دمشق القديمة", "governorate_id": "damascus", "category": "neighborhood", "fact_ar": "من أشهر أحياء دمشق القديمة، تزخر بالبيوت العربية والفنادق البوتيكية والمقاهي التراثية والكنائس التاريخية."},
        {"name_ar": "حي الميدان", "name_en": "Al-Midan", "city_ar": "دمشق", "governorate_id": "damascus", "category": "food_neighborhood", "fact_ar": "حي دمشقي عريق يمتد جنوب السور القديم، يُعد عاصمة الحلويات الدمشقية والمأكولات الشعبية (الكنافة، المعمول، الفتة، الشاورما)."},
        # Rif Dimashq
        {"name_ar": "دير مار تقلا ودير مار سركيس", "name_en": "Mar Takla & Mar Sarkis Monasteries", "city_ar": "معلولا", "governorate_id": "rif_dimashq", "category": "heritage_religious", "fact_ar": "ديران تاريخيان في بلدة معلولا الجبلية بريف دمشق، يربطهما الفج الصخري الشهير في منطقة يتحدث أهلها الآرامية الغربية."},
        {"name_ar": "دير سيدة صيدنايا", "name_en": "Convent of Our Lady of Saidnaya", "city_ar": "صيدنايا", "governorate_id": "rif_dimashq", "category": "heritage_religious", "fact_ar": "أحد أقدم الأديرة المسيحية في الشرق الأوسط، يتربع على قمة صخرية في صيدنايا بريف دمشق منذ القرن السادس الميلادي."},
        {"name_ar": "دير مار موسى الحبشي", "name_en": "Deir Mar Musa al-Habashi", "city_ar": "النبك (القلمون)", "governorate_id": "rif_dimashq", "category": "heritage_hiking", "fact_ar": "دير أثري منعزل في جبال القلمون شرق النبك، يُصعد إليه بدرج حجري جبلي ويشتهر بجدارياته الفريسكو التاريخية ومبادرات الحوار والسياحة الروحية والبيئية."},
        {"name_ar": "بلودان والزبداني", "name_en": "Bloudan & Zabadani", "city_ar": "بلودان والزبداني", "governorate_id": "rif_dimashq", "category": "mountain_resort", "fact_ar": "أشهر مصايف ريف دمشق الجبلية على ارتفاع يقارب 1500م في بلودان، وتشتهر بمناخها الصيفي المعتدل ومطاعمها المطلة ومسارات المشي الجبلي وثلوج الشتاء."},
        # Aleppo
        {"name_ar": "قلعة حلب", "name_en": "Citadel of Aleppo", "city_ar": "حلب القديمة", "governorate_id": "aleppo", "category": "heritage", "fact_ar": "من أضخم وأقدم القلاع في العالم، تتربع على تل صناعي وطبيعي وسط حلب القديمة وتضم البوابة الأيوبية المهيبة وقاعة العرش ومعبد إله العاصفة حدد."},
        {"name_ar": "الجامع الأموي الكبير بحلب", "name_en": "Great Mosque of Aleppo", "city_ar": "حلب القديمة", "governorate_id": "aleppo", "category": "heritage_religious", "fact_ar": "يعود تأسيسه للعهد الأموي ويقع في قلب حلب القديمة بجوار الأسواق المسقوفة، ويشهد أعمال ترميم شاملة بعد تضرر مئذنته السلجوقية التاريخية."},
        {"name_ar": "أسواق حلب المسقوفة (سوق المدينة)", "name_en": "Al-Madina Covered Souqs", "city_ar": "حلب القديمة", "governorate_id": "aleppo", "category": "souq", "fact_ar": "أطول شبكة أسواق تاريخية مسقوفة في العالم (نحو 13 كم تاريخيًا)، تضم أسواق العطارين والسقطية وخان الجمرك وخان الوزير."},
        {"name_ar": "حي الجديدة", "name_en": "Al-Jdayde Quarter", "city_ar": "حلب", "governorate_id": "aleppo", "category": "neighborhood", "fact_ar": "حي تاريخي عريق خارج السور الشمالي لحلب القديمة، اشتهر ببيوته الحجرية ذات الزخارف الفريدة وكنائسه ومطاعمه التراثية."},
        {"name_ar": "قلعة سمعان (كنيسة مار سمعان العمودي)", "name_en": "Church of Saint Simeon Stylites", "city_ar": "دارة عزة، ريف حلب الغربي", "governorate_id": "aleppo", "category": "heritage", "fact_ar": "مجمع كنسي بيزنطي من القرن الخامس الميلادي في جبل سمعان بريف حلب الغربي، وهو جزء من موقع اليونسكو للقرى الأثرية في شمال سوريا."},
        # Homs
        {"name_ar": "قلعة الحصن", "name_en": "Crac des Chevaliers", "city_ar": "الحصن، ريف حمص الغربي", "governorate_id": "homs", "category": "heritage", "fact_ar": "أشهر القلاع الصليبية في العالم، تقع على تلة بازلتية مشرفة على ممر حمص–الساحل في محافظة حمص، ومسجلة في اليونسكو منذ 2006."},
        {"name_ar": "وادي النضارى", "name_en": "Wadi al-Nadara", "city_ar": "ريف حمص الغربي", "governorate_id": "homs", "category": "nature_resort", "fact_ar": "منطقة سياحية خضراء جميلة غرب حمص قرب قلعة الحصن، تضم بلدات مرمريتا والحواش والمشتاية ودير مار جرجس الحميراء، ومشهورة بمسارات المشي والمصايف."},
        {"name_ar": "جامع خالد بن الوليد", "name_en": "Khalid ibn al-Walid Mosque", "city_ar": "حمص", "governorate_id": "homs", "category": "heritage_religious", "fact_ar": "أبرز معالم مدينة حمص، يتميز بعمارته العثمانية الأبلقية ومئذنتيه وقبابه التسع، ويضم ضريح القائد خالد بن الوليد."},
        {"name_ar": "معبد بل وشارع الأعمدة بتدمر", "name_en": "Temple of Bel & Palmyra Colonnade", "city_ar": "تدمر", "governorate_id": "homs", "category": "heritage", "fact_ar": "أهم معالم واحة تدمر الأثرية في بادية حمص؛ شهدت تدمر أضرارًا جسيمة خلال النزاع ولا تزال جهود الترميم والتوثيق مستمرة."},
        # Hama
        {"name_ar": "نواعير حماة", "name_en": "Norias of Hama", "city_ar": "حماة", "governorate_id": "hama", "category": "heritage", "fact_ar": "دواليب مائية خشبية ضخمة على نهر العاصي لرفع المياه إلى القنوات والبساتين، أشهرها الناعورة المحمدية بقطر يقارب 21 مترًا (على القائمة المؤقتة لليونسكو)."},
        {"name_ar": "أفاميا", "name_en": "Apamea", "city_ar": "قلعة المضيق، حماة", "governorate_id": "hama", "category": "heritage", "fact_ar": "مدينة سلوقية ورومانية كبرى شمال غرب حماة مطلة على سهل الغاب، تشتهر بشارعها المعمد ذي الأعمدة الحلزونية الممتد نحو كيلومترين."},
        {"name_ar": "قلعة مصياف", "name_en": "Masyaf Castle", "city_ar": "مصياف، حماة", "governorate_id": "hama", "category": "heritage", "fact_ar": "قلعة تاريخية بارزة غرب حماة عند سفوح الجبال الساحلية، اشتهرت في العصور الوسطى وقربها مصايف وادي العيون."},
        {"name_ar": "قلعة شيزر", "name_en": "Shaizar Castle", "city_ar": "شيزر، حماة", "governorate_id": "hama", "category": "heritage", "fact_ar": "قلعة أثرية مشرفة على نهر العاصي شمال غرب حماة، ارتبطت بالأديب والفارس أسامة بن منقذ."},
        {"name_ar": "وادي العيون", "name_en": "Wadi al-Uyoun", "city_ar": "ريف حماة الغربي (قرب مصياف)", "governorate_id": "hama", "category": "nature_hiking", "fact_ar": "بلدة جبلية خضراء تشتهر بكثرة ينابيعها ومناخها الصيفي اللطيف ومسارات التنزه والهايكنغ."},
        # Latakia
        {"name_ar": "قلعة صلاح الدين", "name_en": "Qal'at Salah El-Din", "city_ar": "الحفة، ريف اللاذقية", "governorate_id": "latakia", "category": "heritage", "fact_ar": "قلعة جبلية محصّنة وسط الغابات شرق اللاذقية، تشتهر بالخندق الصخري المحفور بعمق هائل ومسجلة في اليونسكو منذ 2006 (وهي غير قلعة صلاح الدين في القاهرة)."},
        {"name_ar": "أوغاريت (رأس شمرا)", "name_en": "Ugarit (Ras Shamra)", "city_ar": "شمال اللاذقية", "governorate_id": "latakia", "category": "heritage", "fact_ar": "مملكة كنعانية–فينيقية كبرى شمال اللاذقية اُكتشفت فيها أول أبجدية مسمارية في التاريخ وأقدم نوتة موسيقية معروفة."},
        {"name_ar": "كسب وغابات الفرلق", "name_en": "Kassab & Al-Furluq Forests", "city_ar": "كسب، ريف اللاذقية الشمالي", "governorate_id": "latakia", "category": "nature_hiking", "fact_ar": "بلدة جبلية خضراء محاطة بغابات الصنوبر والسنديان في أقصى شمال غرب اللاذقية قرب شاطئ السمرا ومحمية الفرلق، وتُعد وجهة مثالية للمشي والتخييم."},
        {"name_ar": "صلنفة", "name_en": "Slenfeh", "city_ar": "صلنفة، ريف اللاذقية", "governorate_id": "latakia", "category": "mountain_resort", "fact_ar": "مصيف جبلي مرتفع (~1200م) شرق اللاذقية محاط بغابات الأرز والشوح في قمة النبي يونس، مثالي للصيف والثلج الشتوي ومسارات المشي."},
        {"name_ar": "بحيرات مشقيتا", "name_en": "Mashqita Lakes (Lake 16 Tishreen)", "city_ar": "مشقيتا، ريف اللاذقية", "governorate_id": "latakia", "category": "nature_camping", "fact_ar": "منطقة البحيرات السبع وتلال الصنوبر شمال شرق اللاذقية، مشهورة بالتخييم والهايكنغ والسياحة البيئية والرحلات الريفية."},
        {"name_ar": "مسرح جبلة الروماني", "name_en": "Roman Theatre of Jableh", "city_ar": "جبلة، اللاذقية", "governorate_id": "latakia", "category": "heritage", "fact_ar": "مدرج روماني أثري محفوظ في وسط مدينة جبلة الساحلية جنوب اللاذقية، يعود للقرن الثاني الميلادي."},
        # Tartus
        {"name_ar": "جزيرة أرواد", "name_en": "Arwad Island", "city_ar": "أرواد، طرطوس", "governorate_id": "tartus", "category": "island_heritage", "fact_ar": "الجزيرة المأهولة الوحيدة في سوريا، تبعد نحو 3 كم عن شاطئ طرطوس وتصلها القوارب يوميًا؛ تشتهر بالقلعة الأيوبية والسور الفينيقي وصناعة السفن الخشبية والمطاعم البحرية."},
        {"name_ar": "قلعة المرقب", "name_en": "Al-Marqab (Margat) Castle", "city_ar": "بانياس، طرطوس", "governorate_id": "tartus", "category": "heritage", "fact_ar": "قلعة بازلتية سوداء ضخمة تطل على البحر المتوسط قرب مدينة بانياس في محافظة طرطوس."},
        {"name_ar": "آثار عمريت", "name_en": "Amrit Archaeological Site", "city_ar": "جنوب طرطوس", "governorate_id": "tartus", "category": "heritage", "fact_ar": "موقع فينيقي نادر جنوب طرطوس يضم المعبد المائي المنحوت في الصخر (المعبد الفينيقي) والملعب الأولمبي القديم والمغازل الجنائزية."},
        {"name_ar": "مشتى الحلو وصافيتا والكفرون", "name_en": "Mashta al-Helu, Safita & Al-Kafroun", "city_ar": "ريف طرطوس الجبلي", "governorate_id": "tartus", "category": "mountain_resort", "fact_ar": "ثلاثي المصايف الجبلية الأشهر في ريف طرطوس، وتشتهر ببرج صافيتا التاريخي ومغارة الضوايات والغابات والبيوت الريفية."},
        # Idlib
        {"name_ar": "مملكة إيبلا (تل مرديخ)", "name_en": "Ebla (Tell Mardikh)", "city_ar": "ريف إدلب الشرقي", "governorate_id": "idlib", "category": "heritage", "fact_ar": "إحدى أقدم ممالك الألفية الثالثة قبل الميلاد، كُشف فيها عن أكثر من 17 ألف لوح مسماري وثّقت الحياة السياسية والاقتصادية في سوريا القديمة."},
        {"name_ar": "سرجيلا والبارة وكنيسة قلب لوزة", "name_en": "Serjilla, Al-Bara & Qalb Lozeh", "city_ar": "جبل الزاوية وحارم، إدلب", "governorate_id": "idlib", "category": "heritage", "fact_ar": "من أبرز القرى الأثرية (المدن المنسية) في إدلب ضمن موقع اليونسكو؛ تشتهر سرجيلا بحمامها البيزنطي وقلب لوزة ببازيليكها الحجرية الفريدة."},
        # Daraa & Suwayda
        {"name_ar": "مسرح بصرى الروماني", "name_en": "Roman Theatre of Bosra", "city_ar": "بصرى الشام، درعا", "governorate_id": "daraa", "category": "heritage", "fact_ar": "مدرج روماني من القرن الثاني الميلادي يتسع لنحو 15 ألف متفرج مبني من الحجر البازلتي الأسود ومحاط بقلعة أيوبية حفظته عبر القرون."},
        {"name_ar": "شلالات تل شهاب", "name_en": "Tell Shihab Waterfalls", "city_ar": "تل شهاب، درعا", "governorate_id": "daraa", "category": "nature", "fact_ar": "شلالات طبيعية وطواحين مائية قديمة في وادي اليرموك غرب درعا."},
        {"name_ar": "شهبا (فيليبوبوليس)", "name_en": "Shahba (Philippopolis)", "city_ar": "شهبا، السويداء", "governorate_id": "as_suwayda", "category": "heritage", "fact_ar": "مدينة رومانية بازلتية بناها الإمبراطور الروماني فيليب العربي في القرن الثالث الميلادي وتضم متحفًا للفسيفساء ومسرحًا وحمامات رومانية."},
        {"name_ar": "قنوات (كاناثا)", "name_en": "Qanawat (Canatha)", "city_ar": "قنوات، السويداء", "governorate_id": "as_suwayda", "category": "heritage", "fact_ar": "إحدى مدن حلف الديكابولس القديم في السويداء، تشتهر بمعبد السرايا ومعبد هيليوس وبساتينها الجبلية."},
        {"name_ar": "قلعة صلخد", "name_en": "Salkhad Citadel", "city_ar": "صلخد، السويداء", "governorate_id": "as_suwayda", "category": "heritage", "fact_ar": "قلعة أيوبية ومملوكية مشيدة على فوهة بركان خامد في جنوب شرق السويداء."},
        # East (Deir ez-Zor, Raqqa, Hasakah)
        {"name_ar": "ماري (تل الحريري)", "name_en": "Mari (Tell Hariri)", "city_ar": "البوكمال، دير الزور", "governorate_id": "deir_ez_zor", "category": "heritage", "fact_ar": "عاصمة مملكة ماري العريقة على الفرات (الألفية الثالثة والثانية ق.م)، اشتهرت بقصر زمري ليم وتمثال إيبيح إيل."},
        {"name_ar": "دورا أوروبوس", "name_en": "Dura-Europos", "city_ar": "الصالحية، دير الزور", "governorate_id": "deir_ez_zor", "category": "heritage", "fact_ar": "مدينة أثرية هلنستية ورومانية على الفرات عُرفت بتنوع معابدها وكنائسها المنزلية المبكرة وكنيسها المزخرف."},
        {"name_ar": "قلعة جعبر", "name_en": "Qal'at Ja'bar", "city_ar": "الطبقة، الرقة", "governorate_id": "raqqa", "category": "heritage", "fact_ar": "قلعة تاريخية مبنية من الآجر تقف اليوم على جزيرة داخل بحيرة الفرات في محافظة الرقة."},
        {"name_ar": "الرصافة (سرجيوبوليس)", "name_en": "Resafa (Sergiopolis)", "city_ar": "جنوب الرقة", "governorate_id": "raqqa", "category": "heritage", "fact_ar": "مدينة بيزنطية وأموية مسوّرة من الحجر الجصي اللامع في بادية الرقة."},
        {"name_ar": "تل حلف وتل موزان (أوركيش)", "name_en": "Tell Halaf & Tell Mozan (Urkesh)", "city_ar": "رأس العين والقامشلي، الحسكة", "governorate_id": "al_hasakah", "category": "heritage", "fact_ar": "مواقع أثرية كبرى في محافظة الحسكة تمثل حضارتي حلف وأوركيش الحورية في الجزيرة السورية."},
    ],
    "cuisine": [
        {"region_ar": "دمشق", "governorate_id": "damascus", "dishes_ar": ["الشاكرية", "الفتة الشامية (تسقية بالسمن والزيت)", "اليبرق (ورق العنب)", "حراق بأصبعه", "شيخ المحشي", "البوظة العربية (بكداش)", "الهريسة والمعمول والبقلاوة في الميدان"]},
        {"region_ar": "حلب", "governorate_id": "aleppo", "dishes_ar": ["الكبة الحلبية (أكثر من 40 نوعًا مثل السماقية والسفرجلية والمشوية واللبنية)", "كباب بالكرز", "كباب خشخاش", "المحمرة الحلبية", "المامونية الحلبية (فطور)", "الشعيبيات بالفستق والقشطة"]},
        {"region_ar": "الساحل السوري (اللاذقية وطرطوس)", "governorate_id": "latakia", "dishes_ar": ["الصيادية والسمك المشوي (السلطان إبراهيم واللقز)", "الشنكليش الساحلي", "المكدوس والزيتون الجبلي", "التبولة الجبلية", "اللبنة المدعبلة بالزيت", "الزعتر البري وفطائر الصاج"]},
        {"region_ar": "حمص وحماة", "governorate_id": "homs", "dishes_ar": ["حلاوة الجبن (حمصية وحموية)", "الخبزية والسمسمية الحمصية", "البطرش الحموي (باذنجان مشوي مع لبن ولحمة)", "الشعيبيات", "الفلافل والفتات الشعبية"]},
        {"region_ar": "حوران والسويداء", "governorate_id": "daraa", "dishes_ar": ["المنسف الحوراني (المليحي)", "الزرب والخبز المرقوق (الصاج)", "المغطوطة", "الشنينة والجبن البلدي", "دبس العنب والزبيب الجبلي"]},
        {"region_ar": "دير الزور والرقة والجزيرة", "governorate_id": "deir_ez_zor", "dishes_ar": ["الثريد الديري (الثرود/الفشة واللحم)", "الكليجة الفراتية", "الباميا الديرية", "السمك الفراتي المسقوف/المشوي", "اللبن والجبن الجزراوي"]},
    ],
    "local_platforms_and_logistics": {
        "stays_platforms": [
            {"name": "أهلين (Ahleen)", "url": "ahleen.sy", "focus_ar": "حجز الفنادق والبيوت الريفية وبيوت الضيافة السورية مع خيار الدفع عند الوصول والتنسيق عبر واتساب دون وسطاء."},
            {"name": "سوريا بوكينغ (SyriaBooking)", "url": "syriabooking.sy", "focus_ar": "منصة حجز فندقي وسياحي محلية تغطي دمشق وحلب واللاذقية وطرطوس وحمص مع مبادرات للسياحة المستدامة."},
            {"name": "هلا سوريا (HalaSyria) ورحال (Rahal)", "url": "halasyria.com", "focus_ar": "قنوات حجز محلية لترتيب الإقامة الفندقية دون الحاجة المسبقة لبطاقات ائتمان دولية."},
        ],
        "payment_reality_ar": "البطاقات البنكية الدولية (Visa/Mastercard) لا تعمل بشكل موثوق داخل سوريا غالبًا، لذا تعتمد معظم الحجوزات على خيار الدفع عند الوصول (نقدًا بالليرة السورية أو حسب الاتفاق) مع أهمية التحقق من توفر الطاقة الشمسية أو المولدة الكهربائية على مدار 24 ساعة في مكان الإقامة.",
        "eco_initiatives": [
            {"name_ar": "جمعية أنا السوري (الجمعية السورية للاستكشاف والتوثيق سابقاً)", "activity": "hiking_camping_exploration", "regions_ar": ["مشقيتا واللاذقية", "بلودان والقلمون", "السويداء", "وادي النضارى"], "note_ar": "مبادرة سورية رائدة في توثيق المسارات وتنظيم رحلات المشي الجبلي والتخييم البيئي بإشراف أدلاء محليين."},
            {"name_ar": "الجمعية السورية لحماية الحياة البرية (SSCW)", "activity": "conservation_ecotourism", "regions_ar": ["المحميات الطبيعية السورية"], "note_ar": "تعمل على حماية التنوع الحيوي ودعم السياحة البيئية المسؤولة."},
            {"name_ar": "مبادرات الفروسية وركوب الخيل الريفية", "activity": "horseback_riding", "regions_ar": ["ريف دمشق", "وادي النضارى", "الساحل السوري", "سهل حوران"], "note_ar": "إسطبلات ومزارع ريفية محلية تقدم جولات ركوب خيل وتجارب سياحة بطيئة، ويُفضّل الحجز عبر أدلاء ومضيفين موثقين والتحقق من الموسم والتراخيص."},
        ],
    },
    "verified_official_contacts": {
        "tourism_complaints_labbaik": {
            "name_ar": "مركز «لبيك» للشكاوى ودعم الزوار – وزارة السياحة السورية",
            "name_en": "Labbaik Tourist Support & Complaints Center (Syrian Ministry of Tourism)",
            "short_code": "011137",
            "whatsapp": "+963 934 137 137",
            "email": "137@mots.gov.sy",
            "alt_email": "info@mots.gov.sy",
            "ministry_phone": "+963 11 2270001",
            "evidence_tips_ar": [
                "توثيق اسم المنشأة (مطعم أو فندق) وعنوانها الدقيق وتاريخ ووقت الزيارة",
                "تصوير الفاتورة المفصّلة وقائمة الأسعار المعلنة",
                "ملاحظة أي مواد لم تُطلب وفُرضت على الفاتورة (الأنظمة تمنع احتساب أي ضيافة أو مواد غير مطلوبة)",
                "إرسال الصور والتفاصيل مباشرة إلى واتساب لبيك +963 934 137 137 أو الاتصال على 011137"
            ],
        },
        "emergency_numbers": {
            "police": "112",
            "ambulance": "110",
            "fire": "113",
        },
    },
    "disambiguation_traps": [
        {"trap_id": "bosra_vs_basra", "wrong": "البصرة في العراق", "right": "بصرى الشام في محافظة درعا جنوب سوريا (موقع يونسكو 1980 بمسرحه الروماني البازلتي)."},
        {"trap_id": "palmyra_vs_petra", "wrong": "البتراء في الأردن", "right": "تدمر في محافظة حمص في البادية السورية (موقع يونسكو 1980، مملكة الملكة زنوبيا)، وتختلف عن البتراء النبطية في الأردن."},
        {"trap_id": "saladin_latakia_vs_cairo", "wrong": "قلعة صلاح الدين في القاهرة بمصر", "right": "قلعة صلاح الدين الأيوبي السورية تقع في منطقة الحفة بمحافظة اللاذقية (موقع يونسكو مشترك مع قلعة الحصن عام 2006)، وتختلف عن قلعة صلاح الدين في القاهرة."},
        {"trap_id": "norias_hama_vs_homs", "wrong": "نواعير حمص", "right": "النواعير التاريخية تقع في مدينة حماة على نهر العاصي (وليس حمص)، وهي على القائمة المؤقتة لليونسكو."},
        {"trap_id": "crac_homs_vs_marqab_tartus", "wrong": "قلعة الحصن في طرطوس أو قلعة المرقب في حمص", "right": "قلعة الحصن تقع في ريف حمص الغربي (يونسكو 2006)، بينما قلعة المرقب تقع قرب بانياس في محافظة طرطوس."},
        {"trap_id": "arwad_tartus_vs_latakia", "wrong": "جزيرة أرواد في اللاذقية", "right": "جزيرة أرواد تقع قبالة ساحل مدينة طرطوس (وليس اللاذقية)، وهي الجزيرة المأهولة الوحيدة في سوريا."},
        {"trap_id": "tentative_not_inscribed", "wrong": "نواعير حماة وأوغاريت ومعلولا وأرواد وأفاميا وإيبلا مسجلة رسميًا في اليونسكو", "right": "سوريا لديها 6 مواقع فقط مسجلة رسميًا على لائحة التراث العالمي لليونسكو، أما نواعير حماة وأوغاريت وإيبلا وأفاميا ومعلولا وأرواد وماري ودورا أوروبوس فهي على القائمة المؤقتة لليونسكو وليست مسجلة رسميًا بعد."},
    ],
}


def main() -> None:
    out_path = Path("data/registry/syria_entities.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(REGISTRY, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size:,} bytes)")
    print(f"Governorates: {len(REGISTRY['governorates'])}")
    print(f"UNESCO inscribed: {len(REGISTRY['unesco_inscribed'])}")
    print(f"UNESCO tentative: {len(REGISTRY['unesco_tentative_not_inscribed'])}")
    print(f"Landmarks: {len(REGISTRY['landmarks'])}")
    print(f"Disambiguation traps: {len(REGISTRY['disambiguation_traps'])}")


if __name__ == "__main__":
    main()
