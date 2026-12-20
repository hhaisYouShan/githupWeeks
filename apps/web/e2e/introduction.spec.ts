import {expect, test} from '@playwright/test';

test('介绍自动更新，重新生成失败时保留上次结果', async ({page})=>{
  let stage='running';
  let content: string | null=null;
  await page.route('**/api/v1/**', async route=>{
    const path=new URL(route.request().url()).pathname;
    const reply=(data:unknown,status=200)=>route.fulfill({status,json:{data,data_epoch:null}});
    const repo={
      id:'repo-1',owner:'demo',name:'project',full_name:'demo/project',description:'Original',
      topics:[],metadata_updated_at:null,metrics:{rank:1,stars_total:1},
      introduction:{content,generation_status:stage,stale:stage==='failed',
        active_task_id:stage==='running'?'task':null,error_code:stage==='missing'?'MODEL_NOT_CONFIGURED':null},
    };
    if(path.endsWith('/system/status'))return reply({ready:true});
    if(path.endsWith('/periods'))return reply({periods:[]});
    if(path.endsWith('/weekly'))return reply({items:[repo],languages:[],counts:{all:1}});
    if(path.endsWith('/repositories/resolve'))return reply({
      repository:repo,readme:{fetch_status:'not_found'},metadata_fields:[],chat_gate:{allowed:false},
    });
    if(path.endsWith('/history'))return reply({points:[]});
    if(path.endsWith('/sessions'))return reply({items:[],page:1,total:0});
    if(path.endsWith('/repo-1/introduction/regenerate')){
      expect(route.request().method()).toBe('POST');
      expect(route.request().postDataJSON().idempotency_key).toBeTruthy();
      stage='running';
      return reply({task_id:'task',status:'queued'},202);
    }
    return route.fulfill({status:404});
  });
  await page.goto('/weekly/2026-12-14');
  const intro=page.getByRole('region',{name:'项目介绍'});
  await expect(intro).toContainText('正在生成中文介绍');
  await expect(intro).toContainText('Original');
  stage='succeeded';
  content='自动生成的中文介绍';
  await expect(intro).toContainText(content);
  await page.getByRole('link',{name:'project',exact:true}).click();
  const generate=intro.getByRole('button',{name:'重新生成介绍'});
  await generate.click();
  await expect(intro).toContainText('正在生成中文介绍');
  await expect(generate).toBeDisabled();
  stage='failed';
  await expect(intro).toContainText('生成失败');
  await expect(intro).toContainText(content);
  await expect(intro).toContainText('待更新');
  await expect(generate).toBeEnabled();
  stage='missing';
  await page.reload();
  await expect(intro.getByRole('link',{name:'配置 AI 模型'})).toHaveAttribute('href','/settings?tab=models');
  await expect(intro).toContainText(content);
});
