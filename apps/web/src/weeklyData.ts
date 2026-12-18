export interface Project {
  repo: string;
  language: string;
  description: string;
  stars: number;
  forks: number;
  gain: number;
  study: string;
  idea: string;
}

// 榜单顺序、统计数字与对话示例均为演示内容。
export const projects: Project[] = [
  {
    repo: 'anthropics/claude-code',
    language: 'Shell',
    description: '在终端用自然语言描述任务，让编程助手阅读代码、修改文件并运行测试，帮你定位和修复问题。',
    stars: 98642, forks: 7842, gain: 6421,
    study: '挑一个能稳定复现的小问题，让助手先写失败用例再修复，逐行核对它改了哪些文件以及每处改动的用途。',
    idea: '可以做一个面向新成员的仓库导览工具，让他们从一张工单出发，找到相关模块和最先要跑的测试。',
  },
  {
    repo: 'browser-use/browser-use',
    language: 'Python',
    description: '让智能体在浏览器里识别页面元素、点击按钮和填写表单，自动跨站查找资料并整理结果。',
    stars: 82357, forks: 9640, gain: 4972,
    study: '在本地测试页上改变按钮的位置和文字，观察智能体如何重新找到目标元素，并记录哪些变化会让任务失败。',
    idea: '可以做一个采购比价助手，从多个供应商的公开页面提取同一规格的报价，保留原始链接方便复核。',
  },
  {
    repo: 'public-apis/public-apis',
    language: 'Python',
    description: '按天气、交通、金融等主题整理公开接口，列出认证方式和跨域支持情况，方便快速挑选数据源。',
    stars: 372514, forks: 38912, gain: 3265,
    study: '选两个天气接口，分别在浏览器中请求同一城市的数据，比较跨域限制、字段命名和时间格式。',
    idea: '可以给这份目录加上接口可用性检测，让做原型的人按最近一次成功响应的时间筛选服务。',
  },
  {
    repo: 'ollama/ollama',
    language: 'Go',
    description: '在自己的电脑上下载、管理和运行大语言模型，通过本地接口把文本生成、问答等能力接入现有应用。',
    stars: 167285, forks: 14308, gain: 3514,
    study: '用本地已有的模型分两次总结同一篇文章，分别记录首次加载和再次请求时收到第一个字的耗时。',
    idea: '可以做一个离线会议纪要助手，在本机整理转写文本，让用户点击每条待办就能回到原文核对。',
  },
  {
    repo: 'supabase/supabase',
    language: 'TypeScript',
    description: '将关系型数据库、用户认证、文件存储和实时订阅整合在一起，方便开发团队为网站和移动应用搭建后端。',
    stars: 104853, forks: 12761, gain: 2548,
    study: '做一个双账号笔记本，通过数据库的行级策略限制访问，再切换账号验证用户能否读取彼此的私有笔记。',
    idea: '可以给小型工作室做一个客户交付空间，让客户只看见自己的文件，设计师能实时收到批注。',
  },
  {
    repo: 'alibaba/page-agent',
    language: 'TypeScript',
    description: '把自然语言操作能力嵌入现有网页，让用户直接说出目标，在当前页面完成筛选列表、填写表单等多步操作。',
    stars: 31807, forks: 2639, gain: 2715,
    study: '在订单演示页里试着用一句话完成筛选和排序，再调整表格结构，比较操作结果是否仍然正确。',
    idea: '可以给企业后台加一个自然语言查询框，把用户的描述转换为可见、可修改的筛选条件。',
  },
  {
    repo: 'rustdesk/rustdesk',
    language: 'Rust',
    description: '跨平台远程桌面工具，可通过网络查看和操作另一台设备，也支持自建服务器，适合团队远程协助和设备维护。',
    stars: 112374, forks: 15924, gain: 1987,
    study: '在两台自有设备之间建立会话，分别切换画质与帧率，记录阅读代码和播放视频时的带宽与延迟。',
    idea: '可以做一个家庭设备协助面板，允许家人临时授权远程协助，并在会话结束后自动收回权限。',
  },
  {
    repo: 'vitejs/vite',
    language: 'TypeScript',
    description: '为前端项目提供开发服务器和生产构建工具，修改组件后浏览器可即时更新，减少反复刷新页面的等待时间。',
    stars: 80354, forks: 7429, gain: 1849,
    study: '在一个计数器组件里依次修改样式、组件逻辑和模块导出，观察热更新何时保留计数，何时触发整页刷新。',
    idea: '可以做一个开发插件，把每次保存后重新加载的模块画出来，帮团队找出拖慢热更新的依赖。',
  },
  {
    repo: 'n8n-io/n8n',
    language: 'TypeScript',
    description: '用可视化节点连接不同应用和服务，把接收表单、查询数据库、发送通知等重复工作编排成自动执行的流程。',
    stars: 192478, forks: 54871, gain: 2086,
    study: '用模拟表单串起查询和通知两个步骤，故意让通知失败，再验证重试流程会不会重复写入表单记录。',
    idea: '可以面向独立开发者做一个反馈分发工具，把同类问题归到一张工单，方便统一跟进。',
  },
  {
    repo: 'microsoft/playwright',
    language: 'TypeScript',
    description: '让同一套自动化测试在多种浏览器上运行，模拟用户登录、搜索和提交表单，并在测试失败时回看操作过程。',
    stars: 88236, forks: 5387, gain: 1451,
    study: '给搜索页加一个随机延迟，对比固定等待与按元素状态等待两种写法，再用追踪记录定位失败的步骤。',
    idea: '可以为小团队做一份发布前巡检报告，按业务流程展示不同浏览器中出错的步骤和对应截图。',
  },
  {
    repo: 'vercel/next.js',
    language: 'JavaScript',
    description: '为网站提供页面路由、服务端渲染和静态生成能力，开发者可按页面需求选择合适的内容加载与更新方式。',
    stars: 143562, forks: 30257, gain: 1373,
    study: '给同一份商品目录各写一个静态页面和动态页面，修改价格后测量两边的更新延迟和首屏响应时间。',
    idea: '可以为内容团队做一个页面新鲜度看板，标出哪些文章已发布但仍在向读者展示旧版本。',
  },
  {
    repo: 'langgenius/dify',
    language: 'TypeScript',
    description: '通过可视化工作流连接大语言模型、知识库和外部工具，帮助团队搭建文档问答、客服助手等应用。',
    stars: 138723, forks: 21563, gain: 1638,
    study: '把一份产品手册按两种长度切分，用相同的十个问题测试检索，逐条核对命中的段落能否支持回答。',
    idea: '可以做一个帮助中心内容巡检工具，汇总客服助手找不到依据的问题，生成待补充的文档清单。',
  },
  {
    repo: 'astral-sh/uv',
    language: 'Rust',
    description: '把 Python 版本管理、虚拟环境创建和依赖安装集中到一个工具中，方便团队在不同电脑上复现开发环境。',
    stars: 89215, forks: 2912, gain: 1198,
    study: '用同一份锁文件创建两个干净环境，对比首次安装与缓存命中时的耗时，并检查实际安装的版本是否一致。',
    idea: '可以给培训课程做一个环境自检工具，开课前自动检查解释器与依赖版本，逐项提示差异。',
  },
  {
    repo: 'grafana/grafana',
    language: 'TypeScript',
    description: '将不同来源的监控指标、日志和追踪数据放在同一套仪表盘中，帮助团队发现服务异常并排查性能问题。',
    stars: 76582, forks: 14103, gain: 928,
    study: '把请求量、错误率和响应时间画在同一时间轴上，给测试服务引入延迟，观察哪项指标最先发生变化。',
    idea: '可以做一个版本发布回顾面板，自动标记发布时间，让开发者对比新旧版本的错误率与响应时间。',
  },
  {
    repo: 'localsend/localsend',
    language: 'Dart',
    description: '让同一局域网内的手机和电脑直接互传文件与文字，无需注册账号或上传到云端，适合日常跨设备分享。',
    stars: 73280, forks: 4071, gain: 1082,
    study: '在两台自有设备间分别传输一个大文件和同等大小的多个小文件，比较建立连接和实际传输各花了多久。',
    idea: '可以给摄影棚做一个局域网收片工具，将不同摄影师传来的照片按拍摄场次自动归档。',
  },
  {
    repo: 'open-webui/open-webui',
    language: 'Python',
    description: '为本地和远程大语言模型提供统一的网页对话界面，支持管理会话、切换模型和围绕上传的文档提问。',
    stars: 126734, forks: 18754, gain: 817,
    study: '用两种已配置的模型回答同一组文档问题，逐条检查引用能否定位到原文，并记录每次回答的耗时。',
    idea: '可以为小团队做一个模型试用台，让成员匿名比较同一问题的多个回答，按工作场景汇总偏好。',
  },
];

// 用演示时钟下的每个周一对照快照，漏采日期不伪造历史榜单。
const snapshots: Record<string, number[]> = {
  '2026-12-14': projects.map((_, i) => i),
  '2026-12-07': [1, 3, 4, 11, 8, 7, 14],
  '2026-11-30': [8, 1, 4, 11],
  '2026-11-16': [7, 11, 3, 14, 1, 4],
  '2026-11-09': [14, 1, 4, 3, 7],
  '2026-11-02': [3, 7, 11, 1, 4, 8, 14],
  '2026-10-26': [4, 3, 11, 1, 8],
  '2026-10-19': [11, 1, 14, 8, 3, 7],
  '2026-10-05': [7, 4, 14, 8],
  '2026-09-28': [3, 1, 8, 11, 4],
  '2026-09-21': [1, 14, 8, 4, 7, 3],
  '2026-09-14': [14, 1, 7, 11, 3],
  '2026-09-07': [1, 11, 4, 14],
};
const dates: string[] = [];
for (let time = Date.parse('2026-12-14'); time >= Date.parse('2026-09-07'); time -= 7 * 86400000) {
  dates.push(new Date(time).toISOString().slice(0,10));
}
export const archive = dates.map((date, index) => {
  const [year, month, day] = date.split('-');
  const short = Number(month) + ' 月 ' + day + ' 日';
  const status = !snapshots[date] ? '漏采' : date === '2026-11-30' ? '延迟采集' : '已采集';
  return { date, year, month, short, status, collectedAt: status === '漏采' ? null : date + (status === '延迟采集' ? ' 14:32' : ' 09:00'), index, title: year + ' 年 ' + short };
});
export const weeks = archive.map(w => w.title);
export const missed = archive.filter(w => w.status === '漏采');

export const boards = dates.map((date, offset) => {
  return (snapshots[date] ?? []).map((id, i) => {
    const p = projects[id];
    let streak = 1;
    while (snapshots[dates[offset + streak]]?.includes(id)) streak++;
    const first = !dates.slice(offset + 1).some(d => snapshots[d]?.includes(id));
    const older = dates.slice(offset + 1);
    const previous = older[0];
    const uncertain = Boolean(previous && !snapshots[previous]) || (first && older.some(d => !snapshots[d]));
    const appearance = streak > 1 ? 'consecutive' : uncertain ? 'uncertain' : first ? 'first' : 'returning';
    const summaryStatus = offset === 0 && i === 1 ? 'pending' : offset === 0 && i === 2 ? 'failed' : 'ready';
    return {
      ...p, rank: i + 1, first, streak, appearance, summaryStatus,
      streakUncertain: Boolean(dates[offset + streak] && !snapshots[dates[offset + streak]]),
      stars: Math.round(p.stars * (1 - .012 * offset)),
      forks: Math.round(p.forks * (1 - .01 * offset)),
      gain: Math.round(p.gain * (1 - offset * .04)),
    };
  });
});
export type Entry = typeof boards[number][number];
