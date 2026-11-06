import json
import re

import pytest

from hanluku_system_monitor.config.constants import AppInfo
from hanluku_system_monitor.core.help_translations import HELP_DE, HELP_EN
from hanluku_system_monitor.core.translation_manager import TranslationManager
from hanluku_system_monitor.core.translations import LANG_DE, LANG_EN
from hanluku_system_monitor.ui.widgets.help_window import HelpWindow
from tests.helpers import FakeMainWindow


@pytest.fixture
def translator(tmp_path, monkeypatch):
    monkeypatch.setattr('hanluku_system_monitor.core.translation_manager.CONFIG_DIR', tmp_path)
    return TranslationManager()


def render_help(qtbot, translator):
    main = FakeMainWindow(translator=translator)
    qtbot.addWidget(main)
    window = HelpWindow(main)
    qtbot.addWidget(window)
    return window


def test_current_help_has_matching_complete_language_keys():
    assert HELP_DE.keys() == HELP_EN.keys()
    assert all(key.startswith('help_live_') for key in HELP_DE)
    assert all(isinstance(value, str) and value.strip() for value in [*HELP_DE.values(), *HELP_EN.values()])


@pytest.mark.parametrize('language, labels, words', [
    ('german', LANG_DE, ('Widgets anzeigen', 'CPU Ø', 'CPU Max', 'CPU Last Max', 'RAM Temp', 'GPU Last',
                       'Lüfter zuordnen und benennen', 'Rückgängig', 'Hauptmonitor', 'Intervallmaxima', 'Zeitraum',
                       'aggregation', 'interval_max', 'sample', 'gap', '0 RPM', 'Nicht verfügbar', 'Nicht erkannt')),
    ('english', LANG_EN, ('Show widgets', 'CPU avg.', 'CPU Max', 'CPU Load Max', 'RAM Temp', 'GPU Load',
                        'Assign and name fans', 'Undo', 'primary monitor', 'interval maxima', 'time range',
                        'aggregation', 'interval_max', 'sample', 'gap', '0 RPM', 'Not available', 'Not detected')),
])
def test_help_renders_all_current_topics_without_missing_translation_keys(qtbot, translator, language, labels, words):
    translator.set_language(language)
    window = render_help(qtbot, translator)
    text = window.text_edit.toPlainText()
    assert window.version_label.text() == f"Hanluku {AppInfo.VERSION}"
    assert window.text_edit.isReadOnly()
    assert not re.findall(r'\b(?:help_|widget_metric_)[a-z0-9_]+\b', text)
    assert text.index(labels['help_live_start_heading']) < text.index(labels['help_layout_heading'])
    for word in words:
        assert word in text, word
    assert labels['help_live_custom_step3'] in text
    assert labels['help_live_custom_step5'] in text


@pytest.mark.parametrize('language', ['german', 'english'])
def test_legacy_language_files_do_not_restore_obsolete_instructions(qtbot, tmp_path, monkeypatch, language):
    directory = tmp_path / 'language'
    directory.mkdir()
    language_file = directory / f'{language}.json'
    old_content = {
        'help_monitoring_item3_desc': 'OBSOLETE HISTORY DESCRIPTION',
        'help_custom_intro': 'OBSOLETE CUSTOM SENSOR DESCRIPTION',
        'help_custom_step3': 'OBSOLETE FAN EXAMPLE',
        'help_config_item1_desc': 'OBSOLETE MENU LOCATION',
        'menu_quit': 'MY CUSTOM QUIT LABEL',
    }
    language_file.write_text(json.dumps(old_content), encoding='utf-8')
    monkeypatch.setattr('hanluku_system_monitor.core.translation_manager.CONFIG_DIR', tmp_path)
    translator = TranslationManager()
    translator.set_language(language)
    window = render_help(qtbot, translator)
    text = window.text_edit.toPlainText()
    assert 'OBSOLETE' not in text
    assert 'interval_max' in text
    assert translator.translate('menu_quit') == 'MY CUSTOM QUIT LABEL'
    assert json.loads(language_file.read_text()) == old_content


def test_new_help_keys_still_allow_deliberate_custom_translations(qtbot, tmp_path, monkeypatch):
    directory = tmp_path / 'language'
    directory.mkdir()
    (directory / 'german.json').write_text(json.dumps({'help_live_start_heading': 'Meine Kurzanleitung'}))
    monkeypatch.setattr('hanluku_system_monitor.core.translation_manager.CONFIG_DIR', tmp_path)
    translator = TranslationManager()
    text = render_help(qtbot, translator).text_edit.toPlainText()
    assert 'Meine Kurzanleitung' in text
    assert 'CPU Last Max' in text


def test_language_switch_updates_the_new_help_sections(qtbot, translator):
    window = render_help(qtbot, translator)
    assert 'Lüfter: Drehzahl' in window.text_edit.toPlainText()
    translator.set_language('english')
    window._populate_help_text()
    text = window.text_edit.toPlainText()
    assert 'Fans: speed' in text
    assert 'Lüfter: Drehzahl' not in text
    assert 'CPU Load Max' in text
