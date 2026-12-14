// Shots are [seconds, verdict, headline, detail, camera]. Keep the CLI and replay in sync.
import {readFileSync} from 'node:fs'
import {execFileSync} from 'node:child_process'

const [original,changed,fresh,last]=JSON.parse(readFileSync('web/replay.json'))
const cli=execFileSync('python3',['trust','demo','--fifth-case'],{encoding:'utf8'}).trim().split('\n')
const shell='$ trust demo --fifth-case'
const excerpt=(i,n)=>cli.slice(i,i+n).map(line=>line.trim()).join('\n')
const hashes='Saved   '+original.sha256.slice(0,12)+'\nFile    '+changed.sha256.slice(0,12)
const pair='[−2, −3]    +'+original.fifth_score+' → −'+Math.abs(last.fifth_score)
const ratio=r=>r.correct+'/'+r.total+' correct    '+r.passed+'/'+r.required+' tests'
const start='uvx --from trust-ai-engineering\n  trust demo --fifth-case'
const again=[3,2,'Re-evaluated.',ratio(fresh)+'\nThe report matches the file.','lock']
const pause=[2,2,'What did we miss?','Four examples. Two boundaries.','between']
const reveal=[4,3,'One more input.',pair+'\nExpected positive. Got negative.','plot']
const verdict=[2.5,3,'4/5','Accuracy 80%  <  100%\nOne required test failed.','plot']
const route='pypi.org/project/trust-ai-engineering'
const end=[3.5,4,'Catch stale AI evaluations\nbefore you merge.',start,'mark']
const trailer=[
  [2,1,'All tests passed.',hashes,'macro'],
  [2,1,'Wrong model.','The report belongs to the old file.','split'],
  [3,1,'Same four answers.',ratio(changed)+'\n'+excerpt(5,1),'between'],
  [3,1,'Check the evidence.',shell+'\n'+excerpt(4,2),'screen'],again,pause,reveal,verdict,end
]
const vertical=[
  [2,1,'2/2 tests passed.','But the model changed.','macro'],
  [3,1,'Stale report.',hashes,'split'],
  [2.5,2,'Report updated.',ratio(fresh)+'\nThe file matches again.','lock'],
  [3.5,3,'Add a fifth case.',pair,'plot'],
  [3,3,'4/5 correct.','The model missed the new case.','plot'],
  [4,...end.slice(1)]
]
const feed=[
  [3,0,'Would you merge?',ratio(original),'drift'],
  [3,1,'Check the hashes.',hashes,'split'],again,
  [2.5,2,'Still 100%.','Which case did we miss?','between'],reveal,
  [2,3,'4/5 correct.','One required test failed.','plot'],end
]
const square=[
  [2,1,'4/4 correct.','New weights. Old report.','split'],
  [2,2,'Re-evaluate.','Still 4/4. Add one case.','lock'],
  [2,3,'4/5 correct.',pair,'plot'],
  [2,4,'Replay it.',start,'mark']
]
const guide=[
  [4,0,'The fifth case','A local classifier. No API keys.','drift'],
  [5,0,'Run the experiment.',start,'screen'],
  [5,0,'The rule.','Positive when x > y.\nA tie goes to review.','macro'],
  [5,0,'The original model.',shell+'\n'+excerpt(1,2),'screen'],
  [5,1,'Edit model.json','− weights  [1, −1]    bias  0\n+ weights  [3, −2]    bias −1','split'],
  [6,1,'The report is stale.',excerpt(3,3)+'\n'+hashes,'screen'],
  [5,2,'Evaluate again.',excerpt(6,2),'lock'],
  [4,2,'What did we miss?','The dataset has four examples.','between'],
  [6,3,'Supply a fifth input.',pair+'\nOld model    x − y\nNew model    3x − 2y − 1','plot'],
  [6,3,'Check the result.',excerpt(8,2)+'\nExpected positive. Got negative.','screen'],
  [5,3,'Why CI stops.','80% accuracy < 100% required.\nThe CLI checks cases you supply.','plot'],
  [5,4,'Check every PR.','GitHub Actions   /   workflow step\n\n- uses: NicolasYusim/TRUST-AI-Engineering@v0.3.3\n  with:\n    public: \x27true\x27','screen'],
  [4,...end.slice(1)]
]
export {route}
export const edits={
  trailer:[1920,1080,60,trailer],guide:[1920,1080,30,guide],
  vertical:[1080,1920,30,vertical],feed:[1080,1350,30,feed],square:[1080,1080,30,square],
  social:[1280,640,1,[[1,1,'Your tests passed.\nDid the model change?',hashes,'split']]],
  banner:[1500,500,1,[[1,3,'The fifth case.',pair+'     /     4 of 5 correct','plot']]],
  readme:[1600,600,1,[[1,1,'4/4 correct.\nStale report.',hashes,'split']]],
  teaser:[800,360,12,[[1.5,0,'4/4 correct.','Two tests passed.','drift'],
    [2,1,'New model.','Old evaluation.','split'],[1.5,2,'Re-evaluate.','4/4. Add a fifth input.','lock'],
    [2,3,'4/5 correct.',pair,'plot']]],
  hero:[960,768,30,[[8,0,'','','drift']]],
  states:[1500,1200,1,['drift','split','lock','plot'].map((shot,i)=>[1,i,'','',shot])],
  gallery:[840,600,1,['macro','drift','between','plot','lock','split'].map((shot,i)=>[1,[1,0,2,3,0,1][i],'','',shot])]
}
