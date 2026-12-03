import pandas as pd

MIN_SENTENCES_PER_LANGUAGE = 10_000


def generate_translations(sentences_detailed: pd.DataFrame, links):
    esperanto_sentence_ids = sentences_detailed[sentences_detailed["lang"] == "epo"]["sentence_id"]

    esperanto_links = links[links["from"].isin(esperanto_sentence_ids)]

    esperanto_translation_sentences = sentences_detailed[sentences_detailed["sentence_id"].isin(esperanto_links["to"])]

    languages_by_esperanto_translations = esperanto_translation_sentences["lang"].value_counts()
    # Filter languages with more than MIN_SENTENCES_PER_LANGUAGE esperanto translations
    languages_by_esperanto_translations = languages_by_esperanto_translations[
        languages_by_esperanto_translations > MIN_SENTENCES_PER_LANGUAGE
        ]

    translations = esperanto_translation_sentences[
        esperanto_translation_sentences["lang"].isin(languages_by_esperanto_translations.keys())
    ][["sentence_id", "sentence", "lang", "author"]].rename(
        columns={
            "sentence_id": "translation_id",
            "sentence": "translation",
            "author": "translation_author"
        }
    )

    esperanto_sentences = sentences_detailed[["sentence_id", "sentence"]]

    # Create one table with the following columns: sentence_id, sentence, translation_id, translation, lang, author and
    #  yield each language's translations.
    result = (
        esperanto_sentences.merge(
            esperanto_links,
            left_on="sentence_id",
            right_on="from"
        )
        .merge(
            translations,
            left_on="to",
            right_on="translation_id"
        )
        [["sentence_id", "sentence", "translation_id", "translation", "lang", "translation_author"]]
    )

    for lang in result["lang"].unique():
        if lang != "epo":
            yield lang, result[result["lang"] == lang].drop(columns=["lang"])
