"""A required failure must not be hidden by other successful checks."""
from unittest.mock import Mock

import pytest
from matplotlib.colors import to_rgba
from matplotlib.figure import Figure

from rt_dicom_toolkit.gui.validator_gui import ValidatorGUI
from rt_dicom_toolkit.validator.report import generate_summary_report
from rt_dicom_toolkit.validator.rules import ValidationRules


def summary_for(rules, count, failed=None):
    return {
        'total_files': count, 'matched_files': count,
        'must_anonymize_stats': {
            tag: {'anonymized': count - int(tag == failed), 'not_anonymized': int(tag == failed)}
            for tag in rules.must_anonymize_tags
        },
        'uid_stats': {tag: {'changed': 0, 'not_changed': 0} for tag in rules.uid_tags},
        'structure_stats': {tag: {'preserved': 0, 'not_preserved': 0} for tag in rules.structure_tags},
        'private_tags_stats': {'removed': 0, 'not_removed': 0},
        'modality_stats': {}, 'patient_id_map': {},
    }


@pytest.mark.parametrize('count, tag', [(1, 'PatientID'), (100, 'OtherPatientNames'),
                                        (10000, 'PatientName')])
def test_one_required_failure_blocks_good(count, tag):
    rules = ValidationRules()
    report = generate_summary_report(summary_for(rules, count, tag), rules)
    assert 'Anonymization status: good' not in report
    assert 'Failed required checks: 1' in report
    assert f'❌ {tag}:' in report
    assert '100.0%' not in report.split('---')[0]


def test_good_requires_evaluated_checks():
    rules = ValidationRules()
    assert 'Anonymization status: good' in generate_summary_report(summary_for(rules, 1), rules)
    assert 'Anonymization status: good' not in generate_summary_report(summary_for(rules, 0), rules)


def test_graph_does_not_mark_rounded_failure_green():
    gui = Mock()
    gui.figure = Figure(figsize=(12, 6))
    gui.ax = gui.figure.subplots()
    rules = gui.validator.rules = ValidationRules()
    ValidatorGUI.draw_validation_graphs(gui, summary_for(rules, 10000, 'PatientID'))
    gui.canvas.draw.assert_called_once()
    index = rules.must_anonymize_tags.index('PatientID')
    assert gui.ax.patches[index].get_facecolor() == to_rgba('red')
    assert gui.ax.patches[0].get_facecolor() == to_rgba('green')
    assert gui.ax.texts[index].get_text() != '100.0%'
