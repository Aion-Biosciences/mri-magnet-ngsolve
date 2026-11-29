"""Fusion add-in entry point. Source results are opened read-only.

Command lifecycle follows the Autodesk API command/transaction documentation:
https://help.autodesk.com/cloudhelp/ENU/Fusion-360-API/files/Commands_UM.htm
"""
from pathlib import Path
import html
import importlib
import json
import traceback

import adsk.core
import adsk.fusion

from . import section_data as _section_data
# Fusion may keep relative modules cached when an updated add-in is stopped
# and run again. Refresh the loader so file-format fixes take effect immediately.
_section_data = importlib.reload(_section_data)
load_result = _section_data.load_result
discover_results = _section_data.discover_results
build_section = _section_data.build_section
SectionDataError = _section_data.SectionDataError
from . import fusion_drawing as _fusion_drawing
_fusion_drawing = importlib.reload(_fusion_drawing)
draw_section = _fusion_drawing.build_section
design_placement = _fusion_drawing.design_placement
from . import clearance as _clearance
_clearance = importlib.reload(_clearance)
apply_clearance = _clearance.apply_clearance
find_pocket_conflicts = _clearance.find_pocket_conflicts

COMMAND_ID = 'MagnetStudioSectionSketch'
COMMAND_NAME = '磁石配列の断面スケッチ'
PANEL_ID = 'SolidScriptsAddinsPanel'
HERE = Path(__file__).resolve().parent
_handlers = []
_sessions = []


def results_directory():
    """Installation may supply a local folder; source checkout works as-is."""
    config = HERE / 'settings.json'
    if config.is_file():
        data = json.loads(config.read_text(encoding='utf-8-sig'))
        if data.get('results_directory'):
            return Path(data['results_directory']).expanduser()
    checkout = HERE.parent.parent / 'gui' / 'projects'
    return checkout if checkout.is_dir() else HERE / 'examples'


def _message(text):
    adsk.core.Application.get().userInterface.messageBox(str(text), COMMAND_NAME)


class Session:
    def __init__(self, command):
        self.command = command
        self.handlers = []
        self.result = None
        self.loaded_path = None
        self.error = ''
        self.busy = False
        placement = design_placement(adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct))
        target_help = ('パーツのルートにスケッチを追加します。' if placement == 'part_root'
                       else '新しいコンポーネント内にスケッチを追加します。')
        inputs = command.commandInputs
        command.setDialogInitialSize(560, 540)
        command.setDialogMinimumSize(430, 420)
        command.okButtonText = '断面を作成'
        inputs.addStringValueInput('result_file', '結果・形状 JSON', '')
        inputs.addBoolValueInput('browse_result', 'JSONを選択…', False, str(HERE/'resources'/'open'), False)
        inputs.addBoolValueInput('latest_result', '最新結果を読み込む', False, str(HERE/'resources'/'latest'), False)
        inputs.addValueInput('depth', '奥行 Y', 'mm', adsk.core.ValueInput.createByString('0 mm'))
        inputs.addValueInput('clearance', '磁石との隙間（片側）', 'mm', adsk.core.ValueInput.createByString('0.05 mm'))
        inputs.addTextBoxCommandInput('clearance_help', '',
            '片側のクリアランスです。0.05 mmなら5 mm角の磁石の穴は5.10 mm角になります。<br>'
            '円形は直径が0.10 mm増えます。0 mmで元の磁石輪郭になります。', 3, True)
        inputs.addBoolValueInput('magnets', '磁石を含める', True, '', True)
        inputs.addBoolValueInput('yoke', 'ヨークを別スケッチで追加', True, '', False)
        inputs.addBoolValueInput('fixed', '輪郭を固定して寸法を保持', True, '', True)
        inputs.addTextBoxCommandInput('result_info', '読み込んだ結果', '', 8, True)
        inputs.addTextBoxCommandInput('section_info', '断面の確認', '', 4, True)
        inputs.addTextBoxCommandInput('help', '',
            '自動保存結果と、計算済み形状のGUI「JSON出力」に対応しています。<br>'
            'XZ断面を指定Y位置に作成します（モデル中央 Y=0 mm）。<br>'
            'すべての磁石の穴輪郭を1つのスケッチに作成します。ヨークは別の参照スケッチです。<br>'
            + target_help + '元の結果と既存部品は変更しません。', 5, True)
        self.bind(command.inputChanged, Changed(self))
        self.bind(command.validateInputs, Validate(self))
        self.bind(command.execute, Execute(self))
        self.bind(command.destroy, Destroy(self))
        self.latest(show_error=False)
        self.refresh()

    def bind(self, event, handler):
        event.add(handler)
        self.handlers.append(handler)

    @property
    def inputs(self):
        return self.command.commandInputs

    def latest(self, show_error=True):
        try:
            folder = results_directory()
            records = discover_results(folder)
            if not records:
                raise SectionDataError('保存された最適化結果がありません。JSONを選択してください。\n'+str(folder))
            self.inputs.itemById('result_file').value = str(records[0]['path'])
            self.loaded_path = None
        except (OSError, ValueError) as exc:
            self.error = str(exc)
            if show_error:
                _message(exc)

    def load(self, force=False):
        path = self.inputs.itemById('result_file').value.strip().strip('"')
        if not force and path == self.loaded_path:
            return self.result
        self.result = None
        self.loaded_path = path
        if not path:
            raise SectionDataError('自動保存結果または計算済み形状のGUI出力JSONを選択してください。')
        self.result = load_result(path, archives_directory=results_directory())
        return self.result

    def plan(self, force=False):
        result = self.load(force)
        if result is None:
            raise SectionDataError(self.error or '結果を読み込めません。JSONを再選択してください。')
        depth = self.inputs.itemById('depth')
        if not depth.isValidExpression:
            raise SectionDataError('奥行Yに有効な長さを入力してください。')
        clearance = self.inputs.itemById('clearance')
        if not clearance.isValidExpression:
            raise SectionDataError('片側クリアランスに0以上の有効な長さを入力してください。')
        # Fusion ValueCommandInput.value uses centimetres, even when labeled mm.
        section = build_section(result, depth.value * 10.0,
                                include_magnets=self.inputs.itemById('magnets').value,
                                include_yoke=self.inputs.itemById('yoke').value)
        plan = apply_clearance(section, clearance.value * 10.0)
        conflicts = find_pocket_conflicts(plan)
        if conflicts:
            pairs = '、'.join(f'{a} / {b}' for a, b in conflicts[:3])
            raise SectionDataError('穴同士が接触または重複します。クリアランスを小さくするか配置を変更してください: '+pairs)
        return plan

    def refresh(self):
        try:
            plan = self.plan()
            self.error = ''
            result = self.result
            status = {'converged':'最適化収束', 'iteration_limit':'反復上限で終了',
                      'not_converged':'最適化収束未認定', 'unknown':'最適化の終了状態: 記録なし'}.get(result['optimization_status'], '終了状態は保存記録を参照')
            metrics = result['metrics']
            verification = {'archive_integrity':'自動保存結果', 'matched_archive':'GUI出力形状 · 自動保存結果との一致を確認',
                            'unverified_geometry':'GUI出力形状 · 最適化結果との一致は未確認'}[result['result_verification']]
            rms = f"{metrics['total_RMS_ppm']:.3f} ppm" if 'total_RMS_ppm' in metrics else '記録なし'
            mean = f"{metrics['mean_mT']:.6f} mT" if 'mean_mT' in metrics else '記録なし'
            info = (f"{result['name']}\n{result['result_id']}\n"
                    f"{verification}\n計算開始: {result['started_at_jst'] or '記録なし'}\n"
                    f"{status}\n傾斜込み RMS: {rms}\n"
                    f"平均 |B|: {mean}\n"
                    f"奥行範囲: {result['depth_bounds_mm'][0]:g} ～ {result['depth_bounds_mm'][1]:g} mm")
            self.inputs.itemById('result_info').formattedText = html.escape(info).replace('\n','<br>')
            summary = (f"Y = {plan['depth_mm']:g} mm / 磁石 {plan['magnet_count']} 個 / ヨーク {plan['yoke_count']} 個\n"
                       f"磁石の穴は {1 if plan['magnet_count'] else 0} 個のスケッチにまとめます。\n"
                       f"片側クリアランス {plan['clearance_mm']:g} mm（幅・直径は {2*plan['clearance_mm']:g} mm追加）")
            if plan['yoke_count']:
                summary += f"\nヨークは元寸法の別スケッチを {plan['yoke_count']} 個追加します。"
            if plan.get('warnings'):
                summary += '\n' + '\n'.join(plan['warnings'])
            self.inputs.itemById('section_info').formattedText = html.escape(summary).replace('\n','<br>')
        except (OSError, ValueError, KeyError) as exc:
            self.error = str(exc)
            self.inputs.itemById('section_info').formattedText = '<b>入力を確認してください</b><br>'+html.escape(str(exc))
            if not self.result:
                self.inputs.itemById('result_info').formattedText = '自動保存結果またはGUI出力JSONを読み込みます。'


class Created(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
            if not design:
                _message('デザインのドキュメントを開いてから実行してください。')
                return
            _sessions.append(Session(args.command))
        except Exception:
            _message(traceback.format_exc())


class Changed(adsk.core.InputChangedEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        s = self.session
        if s.busy:
            return
        s.busy = True
        try:
            if args.input.id == 'browse_result':
                dialog = adsk.core.Application.get().userInterface.createFileDialog()
                dialog.title = '自動保存結果またはGUI出力JSONを選択'
                dialog.filter = 'Magnet Studioの保存結果 (*.json)'
                dialog.isMultiSelectEnabled = False
                folder = results_directory()
                if folder.is_dir():
                    dialog.initialDirectory = str(folder)
                if dialog.showOpen() == adsk.core.DialogResults.DialogOK:
                    s.inputs.itemById('result_file').value = dialog.filename
                    s.loaded_path = None
            elif args.input.id == 'latest_result':
                s.latest()
            s.refresh()
        except Exception as exc:
            s.error = str(exc)
            _message(str(exc))
        finally:
            s.busy = False


class Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        try:
            self.session.plan()
            args.areInputsValid = True
        except Exception:
            args.areInputsValid = False


class Execute(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        try:
            app = adsk.core.Application.get()
            design = adsk.fusion.Design.cast(app.activeProduct)
            if not design:
                raise ValueError('デザインのドキュメントを開いてください。')
            # Re-read and verify the file at execution, not only at dialog open.
            plan = self.session.plan(force=True)
            report = draw_section(design, plan, separate=False, fixed=self.session.inputs.itemById('fixed').value)
            app.activeViewport.fit()
            app.log(f"{COMMAND_NAME}: {plan['source']['result_id']}, Y={plan['depth_mm']:g} mm, clearance={plan['clearance_mm']:g} mm per side, {report['sketch_count']} sketches")
        except Exception as exc:
            args.executeFailed = True
            args.executeFailedMessage = str(exc)
            adsk.core.Application.get().log(traceback.format_exc())


class Destroy(adsk.core.CommandEventHandler):
    def __init__(self, session):
        super().__init__()
        self.session = session

    def notify(self, args):
        if self.session in _sessions:
            _sessions.remove(self.session)
        self.session.handlers.clear()


def run(context):
    try:
        ui = adsk.core.Application.get().userInterface
        definition = ui.commandDefinitions.itemById(COMMAND_ID)
        if not definition:
            definition = ui.commandDefinitions.addButtonDefinition(COMMAND_ID, COMMAND_NAME,
                '保存済み最適化結果から指定Y位置の断面を、正確な線・円・円弧のスケッチにします。',
                str(HERE/'resources'/'section'))
        handler = Created()
        definition.commandCreated.add(handler)
        _handlers.append(handler)
        panel = ui.allToolbarPanels.itemById(PANEL_ID)
        if not panel:
            raise RuntimeError('デザインのアドインパネルが見つかりません。')
        control = panel.controls.itemById(COMMAND_ID)
        if not control:
            control = panel.controls.addCommand(definition)
        control.isPromoted = True
    except Exception:
        _message(traceback.format_exc())


def stop(context):
    ui = adsk.core.Application.get().userInterface
    panel = ui.allToolbarPanels.itemById(PANEL_ID)
    control = panel.controls.itemById(COMMAND_ID) if panel else None
    if control:
        control.deleteMe()
    definition = ui.commandDefinitions.itemById(COMMAND_ID)
    if definition:
        definition.deleteMe()
    _handlers.clear()
    _sessions.clear()
