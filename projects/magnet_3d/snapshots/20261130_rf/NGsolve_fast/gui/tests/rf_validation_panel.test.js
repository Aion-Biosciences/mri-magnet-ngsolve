import test from 'node:test';
import assert from 'node:assert/strict';
import {validationMarkup} from '../web/rf_validation_panel.js';
import {rfJobsMarkup} from '../web/rf_panel.js';

test('reference validation keeps unknown diagnostics absent and never claims a calculated user coil',()=>{
  const data={jobs:[{id:'rf_job',status:'running',message:'meshing',numerical_progress:{},elapsed_s:1}],reports:[]};
  const html=validationMarkup(data);
  assert.match(html,/編集中のRF条件を変更する計算ではありません/);
  assert.match(html,/線形残差<\/dt><dd>—/);
  assert.match(html,/検証を中止/);
  assert.match(html,/validation-reference" disabled/);
  assert.doesNotMatch(html,/0\.0000e/);
});

test('failed and incomplete report checks stay distinct, links are encoded, and content is escaped',()=>{
  const html=validationMarkup({reports:[{job_id:'x<&',report:{status:'failed',cases:[{id:'mesh',label:'<model>',status:'incomplete',error:.02}]}}]});
  assert.match(html,/未達/);assert.match(html,/未完了/);assert.match(html,/&lt;model&gt;/);
  assert.match(html,/id=x%3C%26/);assert.doesNotMatch(html,/<model>/);
  assert.match(rfJobsMarkup([{id:'r',action:'validate_reference',status:'completed'}]),/RFジョブはまだ/);
});
