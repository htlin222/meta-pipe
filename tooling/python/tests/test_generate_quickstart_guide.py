from generate_quickstart_guide import project_replacements, replace_placeholders


def test_screening_uses_latest_bibliography_and_protocol(tmp_file, tmp_path):
    tmp_file("01_protocol/pico.yaml", "population: {description: Adults}\n")
    tmp_file("02_search/round-02_dedupe.bib", "@article{a, title={Earlier record}}\n")
    tmp_file("02_search/round-10/dedupe.bib", "@article{a, title={A}}\n@article{b, title={B}}\n")

    values = project_replacements(tmp_path, "screening")

    assert values["RECORD_COUNT"] == "2"
    assert values["POPULATION"] == "Adults"
    assert replace_placeholders("{{POPULATION}}; {{MIN_SAMPLE_SIZE}}", values) == (
        "Adults; {{MIN_SAMPLE_SIZE}}"
    )


def test_fulltext_counts_require_final_decisions(tmp_file, tmp_path):
    decision_file = "03_screening/round-01/decisions.csv"
    tmp_file(decision_file, "record_id,Final_Decision\n1,INCLUDE\n2,maybe\n3,exclude\n")

    values = project_replacements(tmp_path, "fulltext")
    assert values["FULLTEXT_COUNT"] == "2"
    assert values["TOTAL_RECORDS"] == "3"

    tmp_file(decision_file, "record_id,Final_Decision\n1,include\n2,\n")
    assert "FULLTEXT_COUNT" not in project_replacements(tmp_path, "fulltext")
