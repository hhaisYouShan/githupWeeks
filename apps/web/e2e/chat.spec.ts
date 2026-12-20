import {expect,test} from '@playwright/test';

test('README 问答保留失败草稿、刷新续接、停止、重新生成并删除会话',async({page})=>{
  const session={id:'s',repository_id:'r',title:'新会话',selected_model_id:'model',active_generation_id:null as string|null};
  const other={...session,id:'other',title:'历史会话'};
  const source={source_type:'readme',source_version:'2',source_url:'https://github.com/demo/repo#readme',included:true,truncated:true};
  const question={id:'q',sequence_no:1,role:'user',content:'如何安装？',status:'succeeded'};
  const answer={id:'a',sequence_no:2,role:'assistant',content:'安装',status:'streaming',sources:[source],model_name:'test'};
  let exists=false,requested=false,sent=false,regenerated=false,deleted=false;
  const generation={id:'g',generation_type:'initial',assistant_message_id:'a',status:'running',partial_content:'安装中',sources:[source],context_truncated:true};
  await page.route('**/api/v1/**',async route=>{
    const req=route.request(), path=new URL(req.url()).pathname;
    const reply=(data:unknown)=>route.fulfill({json:{data,data_epoch:null}});
    if(path.endsWith('/system/status'))return reply({ready:true});
    if(path.endsWith('/repositories/resolve'))return reply({
      repository:{id:'r',full_name:'demo/repo',name:'repo',topics:[],metrics:{},introduction:{}},
      readme:{fetch_status:'succeeded',content_version:3,usable_for_chat:true,markdown:'# README'},
      metadata_fields:[],chat_gate:{allowed:true},
    });
    if(path.endsWith('/history'))return reply({points:[]});
    if(path.endsWith('/settings/models'))return reply([{id:'model',name:'test',enabled:true}]);
    if(path.endsWith('/sessions')){
      if(req.method()==='POST'){exists=true;return reply(session);}
      const items=deleted?[]:exists?[other,session]:[other];
      return reply({items,total:items.length,page:1,page_size:20});
    }
    if(path.endsWith('/sessions/other'))return reply(other);
    if(path.endsWith('/sessions/other/messages'))return reply({items:[],has_more:false});
    if(path.endsWith('/obsolete/events')){
      deleted=true;
      return route.fulfill({contentType:'text/event-stream',body:'event: reset\ndata: {"status":"deleted"}\n\n'});
    }
    if(path.endsWith('/sessions/s')){
      if(req.method()==='DELETE'){exists=false;return reply({deleted:true});}
      return reply(session);
    }
    if(path.endsWith('/messages')){
      if(req.method()==='GET')return reply({items:sent?[question,answer]:[],has_more:false});
      expect(req.postDataJSON().content).toBe(question.content);
      expect(req.postDataJSON().idempotency_key).toBeTruthy();
      if(!requested){
        requested=true;
        return route.fulfill({status:409,json:{error:{message:'已有任务正在生成'}}});
      }
      sent=true;
      session.active_generation_id=generation.id;
      return reply(generation);
    }
    if(path.endsWith('/g/events'))return route.fulfill({contentType:'text/event-stream',
      body:'event: snapshot\ndata: '+JSON.stringify({generation})+'\n\nevent: delta\ndata: '+JSON.stringify({partial_content:'安装中…',delta:'…'})+'\n\n'});
    if(path.endsWith('/generations/g'))return reply(generation);
    if(path.endsWith('/g/stop')){
      session.active_generation_id=null;
      answer.status=generation.status='stopped';
      answer.content=generation.partial_content;
      return reply(generation);
    }
    if(path.endsWith('/a/regenerate')){
      session.active_generation_id=regenerated?'g3':'g2';
      return reply({...generation,id:session.active_generation_id,generation_type:'regenerate',status:'running',partial_content:''});
    }
    if(path.endsWith('/g2/events')){
      session.active_generation_id=null;
      regenerated=true;
      answer.status='succeeded';
      answer.content='请执行 npm install';
      return route.fulfill({contentType:'text/event-stream',body:'event: terminal\ndata: '+JSON.stringify({
        generation:{...generation,id:'g2',generation_type:'regenerate',status:'succeeded',partial_content:answer.content},
      })+'\n\n'});
    }
    if(path.endsWith('/g3/events')){
      session.active_generation_id=null;
      return route.fulfill({contentType:'text/event-stream',body:'event: terminal\ndata: '+JSON.stringify({
        generation:{...generation,id:'g3',generation_type:'regenerate',status:'failed',error_code:'CREDENTIAL_REQUIRED'},
      })+'\n\n'});
    }
    return route.fulfill({status:404});
  });
  await page.goto('/project/demo/repo');
  const chat=page.getByRole('region',{name:'AI 助手'});
  const button=(name:string)=>chat.getByRole('button',{name,exact:true});
  await button('新建会话').click();
  await expect(chat.getByLabel('历史会话')).toHaveValue('s');
  const input=chat.getByLabel('输入问题');
  await input.fill(question.content);
  await button('发送').click();
  await expect(chat).toContainText('已有任务正在生成');
  await expect(input).toHaveValue(question.content);
  await input.press('Enter');
  await expect(chat.getByLabel('正在生成')).toContainText('安装中…');
  await page.reload();
  await expect(chat.getByLabel('正在生成')).toContainText('安装中…');
  await expect(chat.getByLabel('模型')).toBeDisabled();
  await expect(chat.getByLabel('AI 回答')).toHaveCount(0);
  await button('停止生成').click();
  await expect(chat.getByLabel('AI 回答')).toContainText('已停止');
  await button('重新生成').click();
  await expect(chat.getByLabel('AI 回答')).toContainText('npm install');
  await expect(chat.getByText(question.content,{exact:true})).toHaveCount(1);
  await expect(chat.getByRole('link',{name:'README v2'})).toHaveAttribute('href',source.source_url);
  await expect(chat).toContainText('已裁剪');
  await expect(chat).toContainText('后续回答');
  await page.reload();
  await expect(chat.getByLabel('历史会话')).toHaveValue('s');
  await button('重新生成').click();
  await expect(chat).toContainText('已保留原回答');
  await expect(chat).toContainText('模型鉴权失败');
  await expect(chat.getByLabel('AI 回答')).toContainText('npm install');
  await button('删除会话').click();
  await page.getByRole('button',{name:'确认',exact:true}).click();
  await expect(chat.getByLabel('历史会话')).toHaveValue('other');
  other.active_generation_id='obsolete';
  await page.reload();
  await expect(chat.getByRole('heading',{name:'AI 助手'})).toBeVisible();
  await expect.poll(()=>deleted).toBe(true);
  await expect(input).toHaveCount(0);
});
