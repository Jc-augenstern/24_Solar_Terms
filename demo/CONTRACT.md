# 本机作品共享契约 v1（34城扩展）

目录：frontend/ React TS Vite；backend/ FastAPI；scripts/ Python数据；config/cities.json 唯一城市注册表；data/reports/{city_id}.json（仅已校验发布城市）及独立demo.json；data/methodology/v0.1.json；data/raw/ 缓存；data/tributes.sqlite3。

GET /api/v1/cities -> {cities:[{id,city_id,name,region,category,aliases,representative_point,time_window,report_id,data_status,reason,update_status,update_reason,last_success_report}], demo:{id:'demo',name:'样例城',data_status:'demo',reason:'演示样例，非真实气候结论'}}。城市恰好34个，稳定ID见config/cities.json，旧六城ID不变。分类为直辖市4、大陆省会22、自治区首府5、港澳台代表城市3。data_status: ready / preparing / acquisition_blocked / not_connected / report_missing / invalid_report；样例 demo。ready从实际报告校验生成；若更新失败但旧报告仍有效，保持ready并在reason/update_reason说明。

代表点 source 保存GeoNames原记录、URL、核对时间及原响应路径，crs为WGS84。time_window统一北京时间UTC+08:00及1961—1990/1996—2025。数据报告的source.requests_manifest指向对应城市原始清单，旧北京保留raw/beijing/request_manifest.json，新版可使用raw/{city_id}/manifests/{hash}.json不可变清单。

GET /api/v1/cities/{id}/report -> Report（原始报告不混入计数）。未接入503 not_connected、准备503 preparing、获取受阻503 acquisition_blocked、缺失404 report_missing、JSON损坏500 report_parse_failed、字段/评级不兼容500 report_schema_mismatch、读取失败500 report_unreadable、未知城市404 unknown_city。错误JSON {detail:{code,message}}。城市列表中三种已安装报告读取/结构错误统一为data_status: invalid_report，reason保留具体原因。不以样例或另一城数据兜底。
GET /api/v1/cities/{id}/tributes?experience_id=UUID -> {total,light,flower,terms:{[term_id]:{light,flower}}, recorded:[{term_id,action}]}。
POST /api/v1/cities/{id}/tributes body {experience_id,term_id,action:'light'|'flower',idempotency_key} -> 同计数对象加 recorded_now:boolean。双唯一约束：城市/模式/体验/节气/动作，以及幂等键；冲突参数409。SQLite写入成功才返回成功。
GET /api/v1/methodology/v0.1 -> 方法JSON；GET /api/health -> {ok:true}。

GET /api/v1/data-status -> {schema_version:'1.0',observed_at,status,tasks,budget,ownership,errors}，提供本机数据任务的只读观测。HTTP 200 表示观测完成，顶层 status 为 ready / partial / unavailable，具体文件状态见各字段；响应采用 Cache-Control: no-store。

- tasks：status、source{file,status,sha256}、updated_at、shared_blocker，以及固定34城的 cities。单城包含 city_id/name/status/stages/progress/last_error/resume_at/current_slice；progress 为任务记录的 total/cached/pending/failed/by_status/source，不重新扫描 raw。单城格式错误为 invalid_record，任务集合为 partial。
- budget：status、source、updated_at、limits_source、attempt_count、windows、blocked、clock_ahead_attempts、scope。windows 的 minute/hour/day/month 分别为60秒/3600秒/86400秒/31天滚动窗口，各含 seconds/used/limit/remaining；used 是按尝试账本累计的折算调用，remaining 是本地参考余额。limits_source 为 recorded_limits 或 project_defaults。缺失或异常账本的 used/remaining 为 null。
- blocked/shared_blocker：kind/reason/at/resume_at/active；active 按本地观测时间判断，resume_at 缺失时为 null。过期记录保留供追溯。
- ownership：status/purpose/source_owner/recipient/download_owner/received_at/archive_sha256/source/scope，从 handoff_receipt.json 读取，初始为 unconfigured；purpose 为 offline 或 transfer。
- errors：[{source,code,message}]。缺失、损坏、读取失败、读取过程中变化分别为 missing/invalid/unreadable/changing。源文件独立读取，source.sha256 标识各自观测版本。

观测接口及 scripts/data_status.py CLI 只读取本地文件。请求账本由数据任务保存实际 limits，已有旧账本使用默认参考值。CLI 的 JSON 结构相同，ready 退出0，其余状态退出2。

报告服务按应用实例缓存深校验结果及序列化 JSON；每次请求检查文件身份、大小和纳秒修改/创建时间。原子发布、文件修改、删除或恢复均触发重新读取。城市任务状态逐请求读取。GET 纪念统计的 total/terms/recorded 使用同一 SQLite 读事务；POST 在提交成功后返回计数，WAL 初始化在应用内互斥，跨实例锁竞争采用有限重试。

城市列表对任务元数据的类型异常按单城 failed 处理，有效报告继续 ready；update_reason 为 string|null。方法说明需为 version='v0.1' 的 JSON 对象，错误返回500 invalid_method。数据脚本启动需明确选择 --city、--all、--resume 或 --check。

Report:
```
{
 schema_version:'1.0', report_id:'...', is_demo:boolean,
 city:{id,name,representative_point:{latitude,longitude,description},grid:{latitude,longitude,elevation}},
 data_status:'ready'|'demo', baseline:{start:1961,end:1990}, recent:{start:1996,end:2025},
 source:{name,url,model,attribution,description}, method_version:'v0.1', generated_at:'ISO',
 summary:'数据模板摘要', review_status:'待团队人工审阅',
 quality:{...}, terms:[Term共24个]
}
Term:
```
{id:'lichun',name:'立春',season:'春',order:1,status:'alive'|'critical'|'departed'|'insufficient_data',
 score:number|null,score_display:string,reason:string|null,summary:string,
 culture:{text:string,source_name:string,source_url:string},historical_portrait:string,
 metrics:[{key:'temperature'|'precipitation'|'diurnal_range',name,unit,baseline:number|null,recent:number|null,delta:number|null,baseline_std:number|null,scale:number,weight:number,baseline_n:number,recent_n:number}],
 annual:[{year,start,end,valid:boolean,reason:string|null,temperature:number|null,precipitation:number|null,diurnal_range:number|null}],
 sensitivity:{sensitive:boolean,changes:[]}}
```
以上是形状说明，非JSON文件。season 按立春起春夏秋冬各6项，小寒大寒属于冬；年度按交节公历年归档。score_display由数据层给出（两位小数；若四舍五入跨档用 <40 / <70），前端不计算评级。状态计数允许从terms归纳。样例城市名固定为样例城，与真实城市分离；始终显示“演示样例，非真实气候结论”。

样例与真实使用同一结构。无已故输出“家乡守候卡”，有已故输出“城市讣告”。纪念 experience_id 使用 localStorage 持久化，刷新/重新打开不重建，显式开始新体验才生成新标识。资料不足仍可查看与纪念，但不生成确定评级。

所有报告正文、摘要、曲线、海报同源。运行时无外网依赖。采用本机已安装中文字体可满足本机 Demo，画布需 await document.fonts.ready；不可分发Windows字体文件。
