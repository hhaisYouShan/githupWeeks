import {expect,test,type Page} from '@playwright/test';

const githubUrl='/settings?tab=github';
const saved={token_configured:true,token_mask:'••••3456',revision:1};
const empty={token_configured:false,token_mask:null,revision:0};
const envelope=(data:unknown)=>({data,data_epoch:null});
const next=Date.parse('2026-12-21T01:00:00Z');
const response={
  success:true,message:'GitHub 连接成功',latency_ms:19,error_code:null,
  rate_limit_remaining:0,rate_limit_reset_at:next,
};
const button=(page:Page,name:string)=>page.getByRole('button',{name,exact:true});
const rules=envelope({
  timezone:'Asia/Shanghai',scheduled_weekday:'Monday',scheduled_time:'09:00',
  deadline_weekday:'Saturday',effective_deadline_weekday:'Sunday',
  deadline_time:'00:00',retry_minutes:[5,15,30],next_scheduled_at:next,
});

test.beforeEach(async ({page})=>{
  await page.route('**/api/v1/system/status',route=>route.fulfill({json:envelope({ready:true,maintenance_mode:false})}));
  await page.route('**/api/v1/periods',route=>route.fulfill({json:envelope({periods:[]})}));
  await page.route('**/api/v1/settings/collection',route=>route.fulfill({json:rules}));
});

test('未配置时可匿名测试，显示真实的零额度及北京时间，编辑后旧结果失效',async ({page})=>{
  const tests:unknown[]=[];
  await page.route('**/api/v1/settings/github',route=>route.fulfill({json:envelope(empty)}));
  await page.route('**/api/v1/settings/github/test',route=>{
    const {draft_id,...payload}=route.request().postDataJSON();
    tests.push(payload);
    if(tests.length===2)return route.fulfill({status:503,json:{error:{message:'连接暂时不可用'}}});
    return route.fulfill({json:envelope({...response,draft_id})});
  });
  await page.goto(githubUrl);
  await button(page,'测试连接').click();
  await expect(page.getByText(/剩余请求次数\s*0/)).toBeVisible();
  await expect(page.getByText(/额度重置时间.*2026-12-21 09:00:00/)).toBeVisible();
  await page.getByLabel('Token 操作').selectOption('replace');
  await expect(page.getByText('GitHub 连接成功')).toHaveCount(0);
  const field=page.getByLabel('新 Token');
  await expect(field).toHaveAttribute('type','password');
  await field.fill('invalid token');
  await expect(button(page,'测试连接')).toBeDisabled();
  await field.fill('sample');
  await button(page,'测试连接').click();
  await expect(page.getByText('连接暂时不可用')).toBeVisible();
  await expect(field).toHaveValue('sample');
  await field.fill('changed');
  await expect(page.getByText('连接暂时不可用')).toHaveCount(0);
  expect(tests).toEqual([{use_saved_token:false},{use_saved_token:false,token:'sample'}]);
});

test('草稿变化后忽略迟到的测试结果，保存失败留在原页，保存成功才跳转',async ({page})=>{
  const writes:unknown[]=[];
  let release!:()=>void;
  const delayed=new Promise<void>(resolve=>{release=resolve;});
  await page.route('**/api/v1/settings/github',route=>{
    if(route.request().method()==='GET')return route.fulfill({json:envelope(saved)});
    writes.push(route.request().postDataJSON());
    if(writes.length===1)return route.fulfill({status:503,json:{error:{message:'保存失败'}}});
    return route.fulfill({json:envelope({...saved,revision:2})});
  });
  await page.route('**/api/v1/settings/github/test',async route=>{
    const {draft_id}=route.request().postDataJSON();
    await delayed;
    await route.fulfill({json:envelope({...response,draft_id})});
  });
  await page.goto(githubUrl);
  await page.getByLabel('Token 操作').selectOption('replace');
  const field=page.getByLabel('新 Token');
  await field.fill('first-draft');
  const received=page.waitForResponse('**/api/v1/settings/github/test');
  await button(page,'测试连接').click();
  await field.fill('second-draft');
  release();
  await received;
  await expect(page.getByText('GitHub 连接成功')).toHaveCount(0);
  await button(page,'采集规则').click();
  const dialog=page.getByRole('dialog');
  await dialog.getByRole('button',{name:'取消'}).click();
  await expect(field).toHaveValue('second-draft');
  await button(page,'采集规则').click();
  await button(page,'保存并离开').click();
  await expect(dialog.getByText('保存失败')).toBeVisible();
  await expect(field).toHaveValue('second-draft');
  await expect(page.getByText(/当前 Token.*3456/)).toBeVisible();
  await button(page,'保存并离开').click();
  await expect(page).toHaveURL(/tab=collection/);
  expect(writes).toEqual(Array(2).fill({revision:1,token_action:'replace',token:'second-draft'}));
});

test('已存凭证只显示掩码，清除前可取消或放弃，确认后才生效',async ({page})=>{
  const writes:unknown[]=[];
  await page.route('**/api/v1/settings/github',route=>{
    if(route.request().method()==='GET')return route.fulfill({json:envelope(saved)});
    writes.push(route.request().postDataJSON());
    return route.fulfill({json:envelope({...empty,revision:2})});
  });
  await page.route('**/api/v1/settings/github/test',route=>{
    const {draft_id,...payload}=route.request().postDataJSON();
    expect(payload).toEqual({use_saved_token:true});
    return route.fulfill({json:envelope({...response,draft_id,success:false,error_code:'RATE_LIMITED',message:'GitHub 请求受到限流'})});
  });
  await page.goto('/settings?tab=collection');
  await button(page,'GitHub 配置').click();
  await button(page,'测试连接').click();
  await expect(page.getByText('GitHub 请求受到限流')).toBeVisible();
  await page.getByLabel('Token 操作').selectOption('clear');
  await button(page,'保存').click();
  await page.getByRole('dialog').getByRole('button',{name:'取消'}).click();
  await button(page,'采集规则').click();
  await button(page,'放弃修改').click();
  await expect(page).toHaveURL(/tab=collection/);
  expect(writes).toHaveLength(0);
  await button(page,'GitHub 配置').click();
  await page.getByLabel('Token 操作').selectOption('clear');
  await button(page,'保存').click();
  await button(page,'确认清除').click();
  await expect(page.getByText(/当前 Token.*未配置/)).toBeVisible();
  expect(writes).toEqual([{revision:1,token_action:'clear'}]);
});

test('采集规则读取失败允许重试，显示生效窗口和下次时间，不能编辑',async ({page})=>{
  let offline=true;
  await page.route('**/api/v1/settings/collection',route=>route.fulfill(
    offline ? {status:503,json:{error:{message:'读取失败'}}} : {json:rules}
  ));
  await page.goto('/settings?tab=collection');
  await expect(page.getByText('读取失败')).toBeVisible();
  await expect(page.getByText('下次采集')).toHaveCount(0);
  offline=false;
  await button(page,'重试').click();
  await expect(page.getByText('每周一 09:00')).toBeVisible();
  await expect(page.getByText(/3 次.*5、15、30 分钟/)).toBeVisible();
  await expect(page.getByText(/周日 00:00.*周六 00:00/)).toBeVisible();
  await expect(page.getByText('2026-12-21 09:00:00')).toBeVisible();
  await expect(button(page,'保存')).toHaveCount(0);
  await expect(button(page,'取消')).toHaveCount(0);
});
