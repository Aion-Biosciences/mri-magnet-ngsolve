import test from 'node:test';
import assert from 'node:assert/strict';
import {savedProjectMarkup, savedResultMarkup, resultDownloadURL, compactDerivedQuantities, projectUserLabel} from '../web/saved_results.js';

test('condition rows expose generated filenames and escape user-supplied names', () => {
  const html = savedProjectMarkup({id:'condition-1',name:'<model>',filename:'M10I8O2_A5_D60_ROI15x15x3.json',saved_at:'2026-11-29T00:00:00Z'});
  assert.match(html,/&lt;model&gt;/);
  assert.match(html,/M10I8O2_A5_D60_ROI15x15x3\.json/);
  assert.doesNotMatch(html,/磁場・評価量を内包/);
});

test('portable single results describe the one-solve result without implying optimization convergence', () => {
  const archive = {mode:'single',self_contained:true,filename:'single.magnetresult',started_at_jst:'2026-11-29T09:00:00+09:00',metrics:{mean_mT:48.5,total_RMS_ppm:21}};
  const html = savedProjectMarkup({id:'single-1',kind:'simulation_result',name:'case',result_archive:archive});
  assert.match(html,/単発解析結果/);
  assert.match(html,/条件・磁場・評価量を内包 \/ 単独再読込可/);
  assert.match(savedResultMarkup(archive),/初期条件で1回計算/);
  assert.doesNotMatch(html,/最適化収束|最適化結果 · 自動保存/);
});

test('NMR bundles explicitly identify included evaluations without implying a new optimization or auto-save', () => {
  for (const mode of ['single','optimize']) {
    const archive={mode,self_contained:true,nmr_evaluation_id:'nmr_123',filename:'nmr.magnetresult',optimization_status:'iteration_limit',metrics:{mean_mT:48.5,total_RMS_ppm:21}};
    const expected=mode==='single'?'NMR評価付き単発解析結果':'NMR評価付き最適化結果';
    const row=savedProjectMarkup({id:'nmr-result',name:'case',result_archive:archive});
    const notice=savedResultMarkup(archive);
    assert.ok(row.includes(expected));assert.ok(notice.includes(expected+'を保存しました'));
    assert.match(row,/条件・磁場・評価量・NMR評価を内包/);assert.match(notice,/条件・磁場・評価量・NMR評価を内包/);
    assert.doesNotMatch(row,/自動保存/);assert.doesNotMatch(notice,/自動保存/);
    if(mode==='single'){assert.match(notice,/初期条件で1回計算/);assert.doesNotMatch(row,/最適化収束/);}
  }
});

test('legacy reference JSON is never described as containing portable fields', () => {
  const archive = {filename:'legacy.json',job_id:'gui_old',metrics:{mean_mT:50,total_RMS_ppm:15}};
  const row = savedProjectMarkup({id:'legacy',name:'old',kind:'optimization_result',result_archive:archive});
  assert.match(row,/元の計算フォルダを参照/);
  assert.match(savedResultMarkup(archive),/結果一式の出力で内包形式に変換/);
  assert.doesNotMatch(row,/単独再読込可/);
  assert.doesNotMatch(savedResultMarkup(archive),/単独再読込可/);
});

test('RF condition packages identify retained DC metrics without claiming an RF solve or automatic optimization', () => {
  const archive = {mode:'optimize',self_contained:true,rf_design_id:'rfdesign_123',
    filename:'RF_PCB.magnetresult',optimization_status:'iteration_limit',metrics:{mean_mT:52.7,total_RMS_ppm:100}};
  const row = savedProjectMarkup({id:'rf-bundle',name:'case',result_archive:archive});
  const notice = savedResultMarkup(archive);
  assert.match(row,/静磁場結果＋RF設計条件/);
  assert.match(notice,/静磁場結果とRF設計条件を保存/);
  for (const html of [row,notice]) {
    assert.match(html,/RF求解は未実施/);
    assert.match(html,/52.7 mT/);
    assert.doesNotMatch(html,/自動保存/);
  }
});

test('bundle download URLs encode the result identifier as one path component', () => {
  assert.equal(resultDownloadURL('bundle one/#?'),'/api/results/bundle%20one%2F%23%3F/download');
  assert.equal(resultDownloadURL(null),null);
});

test('computed RF archives identify actual RF fields and keep DC metrics labelled as the reference',()=>{
  const archive={mode:'optimize',self_contained:true,rf_design_id:'rfdesign_123',rf_result_id:'rfresult_123',
    rf_started_at:'2026-11-29T12:00:00Z',filename:'RF_PCB_Q42.magnetresult',metrics:{mean_mT:52.7,total_RMS_ppm:100}};
  for(const html of [savedProjectMarkup({id:'bundle',name:'case',result_archive:archive}),savedResultMarkup(archive)]){
    assert.match(html,/複素RF場|複素場/);assert.match(html,/参照静磁場/);assert.match(html,/RF計算開始/);
    assert.doesNotMatch(html,/RF求解は未実施/);
  }
});

test('working labels survive a generated physical title and retain an original label fallback', () => {
  assert.equal(projectUserLabel({name:'磁石10個',metadata:{user_label:'試作 B',original_label:'古い名称'}}),'試作 B');
  assert.equal(projectUserLabel({name:'磁石10個',metadata:{original_label:'試作 A'}}),'試作 A');
  assert.equal(projectUserLabel({name:'初期ラベル'}),'初期ラベル');
});

test('RF optimization archives separate completed search from numerical validation', () => {
  for (const validated of [false, true]) {
    const archive = {self_contained:true,rf_result_id:'rfresult_opt',
      rf_summary:{optimization_status:'completed',optimization_validated_final:validated}};
    for (const html of [savedResultMarkup(archive),savedProjectMarkup({id:'opt',result_archive:archive})]) {
      assert.match(html,/RF探索計算終了/);
      assert.doesNotMatch(html,/RF最適化は未実施/);
      assert.ok(html.includes(validated?'最終数値精度確認済み':'暫定・最終数値精度は未認定'));
    }
  }
});

test('derived inspector preserves definitions, units and small vectors without rendering field arrays', () => {
  const value = {units:{field:'T',field_gradient:'T/m'},definitions:{planar_gradient:'断面内 |∇|B||'},
    planes:[{plane:'xz',statistics:{mean:0.04,min:null},point_mm:[0,0,40],values_T:Array.from({length:10000},(_,i)=>i)}]};
  const compact = compactDerivedQuantities(value);
  assert.deepEqual(compact.units,value.units);
  assert.deepEqual(compact.definitions,value.definitions);
  assert.deepEqual(compact.planes[0].point_mm,[0,0,40]);
  assert.deepEqual(compact.planes[0].statistics,{mean:0.04,min:null});
  assert.equal(compact.planes[0].values_T.sample_count,10000);
  assert.ok(JSON.stringify(compact).length<1000);
  assert.equal(value.planes[0].values_T.length,10000);
});
