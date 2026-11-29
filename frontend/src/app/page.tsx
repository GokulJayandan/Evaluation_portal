"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowLeft, ArrowRight, BarChart3, Check, ClipboardList, Download, Flag, LayoutDashboard, LockKeyhole, LogOut, Plus, RefreshCw, Search, ShieldCheck, SlidersHorizontal, Sparkles, Users, X } from "lucide-react";
import { API, BoardRow, Criterion, Evaluation, EventItem, json, makeIdempotencyKey, restoreSession, setCsrf, TeamItem, User } from "@/lib/api";
import { Providers } from "./providers";

const loginSchema = z.object({ identifier: z.string().min(1), password: z.string().min(1), otp: z.string().optional() });
type LoginForm = z.infer<typeof loginSchema>;
const blankLogin: LoginForm = { identifier: "", password: "", otp: "" };
const starterCriteria = [
  { key: "innovation", name: "Innovation", description: "Originality and creativity", max_score: "20", decimal_places: 0, required: true, enabled: true, display_order: 0 },
  { key: "technical", name: "Technical implementation", description: "Execution quality and technical depth", max_score: "25", decimal_places: 0, required: true, enabled: true, display_order: 1 },
  { key: "problem", name: "Problem solving", description: "Fit and effectiveness of the solution", max_score: "20", decimal_places: 0, required: true, enabled: true, display_order: 2 },
  { key: "presentation", name: "Presentation", description: "Clarity of demo and explanation", max_score: "15", decimal_places: 0, required: true, enabled: true, display_order: 3 },
  { key: "impact", name: "Practical impact", description: "Potential value and feasibility", max_score: "20", decimal_places: 0, required: true, enabled: true, display_order: 4 },
];

export function Login({ onLogin }: { onLogin: (user: User, csrf: string) => void }) {
  const { register, handleSubmit, reset, formState: { errors, isSubmitting } } = useForm<LoginForm>({ resolver: zodResolver(loginSchema), defaultValues: blankLogin });
  const [portal, setPortal] = useState<"admin" | "evaluator" | null>(null);
  const [otpRequired, setOtpRequired] = useState(false);
  const [mfaSetupSecret, setMfaSetupSecret] = useState("");
  const [error, setError] = useState("");
  const submit = async (values: LoginForm) => {
    setError("");
    try {
      const payload = { ...values, otp: values.otp?.trim() || undefined };
      const result = await json<{user?: User; csrf_token?: string; mfa_setup_required?: boolean; mfa_secret?: string}>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(payload) });
      if (result.mfa_setup_required && result.mfa_secret) {
        setMfaSetupSecret(result.mfa_secret);
        setOtpRequired(true);
        setError("");
        return;
      }
      if (!result.user || !result.csrf_token) throw new Error("Sign-in response was incomplete. Please try again.");
      const expectedRole = portal === "admin" ? "ADMIN" : "EVALUATOR";
      if (result.user.role !== expectedRole) {
        setCsrf(result.csrf_token);
        await json("/api/v1/auth/logout", { method: "POST" });
        setCsrf("");
        throw new Error(`This is not an ${portal === "admin" ? "administrator" : "evaluator"} account. Choose the ${portal === "admin" ? "evaluator" : "admin"} sign-in option.`);
      }
      setMfaSetupSecret("");
      setCsrf(result.csrf_token); onLogin(result.user, result.csrf_token);
    } catch (e) {
      const message = (e as Error).message;
      if (portal === "admin" && message === "Authenticator code required") {
        setOtpRequired(true);
        setError("Enter the current code from your authenticator app.");
      } else setError(message);
    }
  };
  const choosePortal = (next: "admin" | "evaluator") => { reset(blankLogin); setOtpRequired(false); setMfaSetupSecret(""); setPortal(next); setError(""); };
  return <main className="login-wrap"><section className="login-card">
    <div className="brand"><span className="brand-mark"><Sparkles size={18}/></span><span>evalu8</span></div>
    {!portal && <>
      <h1>Welcome to evalu8</h1><p className="subtle">Choose your workspace to continue.</p>
      <div className="portal-options">
        <button type="button" className="portal-option" onClick={()=>choosePortal("admin")}><span className="portal-icon"><LockKeyhole size={18}/></span><span className="portal-copy"><strong>Administrator</strong><small>Manage events, teams, judging and results</small></span><ArrowRight size={16}/></button>
        <button type="button" className="portal-option" onClick={()=>choosePortal("evaluator")}><span className="portal-icon evaluator"><ClipboardList size={18}/></span><span className="portal-copy"><strong>Evaluator</strong><small>Review assigned teams and submit scores</small></span><ArrowRight size={16}/></button>
      </div>
      <p className="subtle" style={{marginTop:20}}>Secure sign in for every judging workspace.</p>
    </>}
    {portal && <>
    <button type="button" className="login-back" onClick={()=>{reset(blankLogin);setOtpRequired(false);setMfaSetupSecret("");setPortal(null);setError("");}}><ArrowLeft size={14}/> Choose a different workspace</button>
    <h1>{portal === "admin" ? "Administrator sign in" : "Evaluator sign in"}</h1><p className="subtle">{portal === "admin" ? "Manage your events and evaluation workspace." : "Sign in to review your assigned teams."}</p>
    {error && <div className="notice error" role="alert">{error}</div>}
    {mfaSetupSecret && <div className="notice" role="status"><strong>Set up your authenticator before signing in.</strong><p>Add this one-time setup key to your authenticator app, then enter its current code below.</p><code>{mfaSetupSecret}</code></div>}
    <form onSubmit={handleSubmit(submit)}>
      <div className="field"><label htmlFor="identifier">{portal === "admin" ? "Administrator name" : "Name or evaluator ID"}</label><input id="identifier" className="input" autoComplete="username" placeholder={portal === "admin" ? "Your name" : "Your name or EV-1042"} {...register("identifier")}/>{errors.identifier && <small className="subtle">Enter your login ID.</small>}</div>
      <div className="field"><label htmlFor="password">Password</label><input id="password" className="input" type="password" autoComplete="current-password" {...register("password")}/></div>
      {portal === "admin" && otpRequired && <div className="field"><label htmlFor="otp">Authenticator code</label><input id="otp" className="input" inputMode="numeric" autoComplete="one-time-code" maxLength={8} placeholder="6-digit code" {...register("otp")}/></div>}
      <button className="btn btn-primary" style={{width:"100%",marginTop:8}} disabled={isSubmitting}>{isSubmitting ? "Signing in…" : <>Continue <ArrowRight size={14}/></>}</button>
    </form>
    </>}
    <div className="login-meta"><span><ShieldCheck size={13}/> Secure sign in</span><span>Admin · Evaluator</span></div>
  </section></main>;
}

function AppView() {
  const qc = useQueryClient();
  const [user,setUser] = useState<User|null>(null);
  const [booting,setBooting] = useState(true);
  const [activeTab,setActiveTab] = useState("overview");
  const [eventId,setEventId] = useState("");
  const [selectedTeam,setSelectedTeam] = useState("");
  const [query,setQuery] = useState("");
  const [notice,setNotice] = useState("");
  const isAdmin = user?.role === "ADMIN";

  useEffect(() => { restoreSession().then(setUser).catch(()=>{}).finally(()=>setBooting(false)); },[]);
  const eventsQ = useQuery({ queryKey:["events"], queryFn:()=>json<EventItem[]>("/api/v1/events"), enabled:!!user });
  const activeEventId=eventId||eventsQ.data?.[0]?.id||"";
  const dashQ = useQuery({ queryKey:["dashboard",user?.role], queryFn:()=>json<Record<string,unknown>>(isAdmin?"/api/v1/admin/dashboard":"/api/v1/evaluator/dashboard"), enabled:!!user });
  const teamsQ = useQuery({ queryKey:["teams",activeEventId,query], queryFn:()=>json<TeamItem[]>(`/api/v1/events/${activeEventId}/teams?q=${encodeURIComponent(query)}`), enabled:!!user && !!activeEventId });
  const criteriaQ = useQuery({ queryKey:["criteria",activeEventId], queryFn:()=>json<Criterion[]>(`/api/v1/events/${activeEventId}/criteria`), enabled:!!user && !isAdmin && !!activeEventId });
  const mineQ = useQuery({ queryKey:["mine",activeEventId], queryFn:()=>json<Evaluation[]>(`/api/v1/events/${activeEventId}/my-evaluations`), enabled:!!user && !isAdmin && !!activeEventId });
  const boardQ = useQuery({ queryKey:["board",activeEventId], queryFn:()=>json<{items:BoardRow[];updated_at:string}>(`/api/v1/admin/events/${activeEventId}/leaderboard`), enabled:!!user && !!isAdmin && !!activeEventId, refetchInterval:60000 });
  const evals = useMemo(()=>mineQ.data??[],[mineQ.data]);
  const currentEval = evals.find(e=>e.team_id===selectedTeam);
  const [scoreOverride,setScoreOverride] = useState<{teamId:string;revision:number;value:Record<string,{score:string;comment:string}>}|null>(null);
  const scores=useMemo(()=>{
    if(scoreOverride?.teamId===selectedTeam&&scoreOverride.revision===(currentEval?.revision??0))return scoreOverride.value;
    const result:Record<string,{score:string;comment:string}>={};
    for(const c of criteriaQ.data??[]){const found=currentEval?.scores.find(s=>s.criterion_id===c.id);result[c.id]={score:found?.score??"",comment:found?.comment??""};}
    return result;
  },[scoreOverride,selectedTeam,currentEval?.revision,currentEval?.scores,criteriaQ.data]);

  const refreshAll = async()=>{ await qc.invalidateQueries(); await eventsQ.refetch(); setNotice("Workspace refreshed."); };
  const logout = async()=>{ try{await json("/api/v1/auth/logout",{method:"POST"});}finally{setUser(null);setCsrf("");qc.clear();} };
  if(booting) return <main className="login-wrap"><div className="login-card"><div className="skeleton"/></div></main>;
  if(!user) return <Login onLogin={(who)=>{setUser(who);void qc.invalidateQueries();}}/>;

  if(user.must_change_password) return <PasswordChange user={user} onDone={()=>restoreSession().then(setUser).catch(()=>{})}/>;

  const mutate = async(path:string,body?:unknown,method="POST")=>{
    try { const result=await json(path,{method,...(body===undefined?{}:{body:JSON.stringify(body)})}); setNotice("Changes saved."); await qc.invalidateQueries(); return result; }
    catch(e){setNotice((e as Error).message);throw e;}
  };
  const selectedEvent=eventsQ.data?.find(e=>e.id===activeEventId);

  const nav=isAdmin?[
    {id:"overview",label:"Overview",icon:<LayoutDashboard size={17}/>},{id:"events",label:"Events",icon:<Flag size={17}/>},{id:"teams",label:"Teams",icon:<Users size={17}/>},{id:"evaluators",label:"Evaluators",icon:<ShieldCheck size={17}/>},{id:"criteria",label:"Criteria",icon:<SlidersHorizontal size={17}/>},{id:"results",label:"Results",icon:<BarChart3 size={17}/>},{id:"security",label:"Security",icon:<LockKeyhole size={17}/>},
  ]:[{id:"overview",label:"My workspace",icon:<LayoutDashboard size={17}/>},{id:"evaluate",label:"Evaluate teams",icon:<ClipboardList size={17}/>}];

  return <div className="shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Sparkles size={18}/></span><span>evalu8</span></div>
      <div className="nav-label">Workspace</div>
      <nav aria-label="Main navigation">{nav.map(item=><button key={item.id} className={`nav-item ${activeTab===item.id?"active":""}`} onClick={()=>setActiveTab(item.id)}>{item.icon}<span>{item.label}</span></button>)}</nav>
      <div className="sidebar-spacer"/>
      <div className="profile"><div className="avatar">{user.display_name.slice(0,1).toUpperCase()}</div><div><strong>{user.display_name}</strong><small>{isAdmin?"Administrator":`Evaluator ${user.evaluator_code??""}`}</small></div></div>
    </aside>
    <main className="main">
      <div className="topbar"><div><div className="eyebrow">{isAdmin?"Control room":"Evaluator portal"} · {new Date().toLocaleDateString(undefined,{weekday:"long",month:"long",day:"numeric"})}</div><h1>{pageTitle(activeTab,isAdmin)}</h1><div className="subtle">{pageSubtitle(activeTab,isAdmin)}</div></div><div className="toolbar"><button className="btn" onClick={()=>void refreshAll()} aria-label="Refresh data"><RefreshCw size={14}/> Refresh</button><button className="btn" onClick={()=>void logout()} aria-label="Sign out"><LogOut size={14}/></button></div></div>
      {notice&&<div className={`notice ${notice.includes("saved")||notice.includes("refreshed")?"success":"error"}`} role="status">{notice}<button className="btn-small" style={{float:"right",border:0,background:"transparent"}} onClick={()=>setNotice("")} aria-label="Dismiss"><X size={13}/></button></div>}
      {isAdmin&&<div className="row" style={{marginBottom:18}}><label className="subtle" htmlFor="event-select">Active event</label><select id="event-select" className="select" style={{maxWidth:360}} value={activeEventId} onChange={e=>{setEventId(e.target.value);setSelectedTeam("")}}><option value="">Choose an event</option>{(eventsQ.data??[]).map(e=><option key={e.id} value={e.id}>{e.name}</option>)}</select></div>}
      {isAdmin&&activeTab==="overview"&&<AdminOverview data={dashQ.data} events={eventsQ.data??[]} onOpen={()=>setActiveTab("events")}/>}
      {isAdmin&&activeTab==="events"&&<AdminEvents events={eventsQ.data??[]} onCreate={body=>mutate("/api/v1/admin/events",body).then(()=>eventsQ.refetch())} onSetupCriteria={async id=>{const result=await mutate(`/api/v1/admin/events/${id}/criteria-versions`,{criteria:starterCriteria}) as {id:string};await mutate(`/api/v1/admin/events/${id}/criteria-versions/${result.id}/publish`);await eventsQ.refetch()}} onChange={async(id,action)=>{await mutate(`/api/v1/admin/events/${id}/${action}`);await eventsQ.refetch()}}/>}
      {isAdmin&&activeTab==="teams"&&<AdminTeams eventId={activeEventId} teams={teamsQ.data??[]} onCreate={body=>mutate(`/api/v1/admin/events/${activeEventId}/teams`,body)} onImport={async file=>{const form=new FormData();form.set("file",file);return json(`/api/v1/admin/events/${activeEventId}/teams/import`,{method:"POST",body:form})}}/>}
      {isAdmin&&activeTab==="evaluators"&&<AdminEvaluators eventId={activeEventId} onCreate={body=>mutate("/api/v1/admin/evaluators",body)} onReload={()=>qc.invalidateQueries({queryKey:["evaluators"]})}/>}
      {isAdmin&&activeTab==="criteria"&&<CriteriaManager key={activeEventId} event={selectedEvent} onPublish={async criteria=>{const version=await mutate(`/api/v1/admin/events/${activeEventId}/criteria-versions`,{criteria}) as {id:string};await mutate(`/api/v1/admin/events/${activeEventId}/criteria-versions/${version.id}/publish`);await eventsQ.refetch()}}/>}
      {isAdmin&&activeTab==="security"&&<MfaSetup/>}
      {isAdmin&&activeTab==="results"&&<Results event={selectedEvent} data={boardQ.data} refresh={()=>boardQ.refetch()}/>}
      {!isAdmin&&activeTab==="overview"&&<EvaluatorOverview data={dashQ.data} events={eventsQ.data??[]} onChoose={id=>{setEventId(id);setActiveTab("evaluate")}}/>}
      {!isAdmin&&activeTab==="evaluate"&&<div className="grid two">
        <section className="card"><div className="row"><div><h2>Choose a team</h2><p className="subtle">Every team in your assigned event is available to you.</p></div><select className="select" style={{maxWidth:180}} value={activeEventId} onChange={e=>{setEventId(e.target.value);setSelectedTeam("")}}><option value="">Select event</option>{(eventsQ.data??[]).map(e=><option key={e.id} value={e.id}>{e.name}</option>)}</select></div>
          <div className="field"><label htmlFor="team-search">Find a team</label><div style={{position:"relative"}}><Search size={15} style={{position:"absolute",left:12,top:12,color:"#8390a4"}}/><input id="team-search" className="input" style={{paddingLeft:35}} placeholder="Search team ID, name or project" value={query} onChange={e=>setQuery(e.target.value)}/></div></div>
          <div className="team-list">{(teamsQ.data??[]).map(t=><button key={t.id} className={`team-choice ${selectedTeam===t.id?"active":""}`} onClick={()=>setSelectedTeam(t.id)}><div className="row"><span className="team-code">{t.team_code}</span>{t.my_evaluation_state&&<span className="badge">{t.my_evaluation_state}</span>}</div><strong style={{display:"block",marginTop:6}}>{t.name}</strong><span className="subtle">{t.project_title}</span></button>)}{!teamsQ.isLoading&&!teamsQ.data?.length&&<div className="notice">No teams found for this event.</div>}</div>
        </section>
        <section className="card">{selectedTeam?<EvaluationForm eventId={activeEventId} team={teamsQ.data?.find(t=>t.id===selectedTeam)} criteria={criteriaQ.data??[]} evaluation={currentEval} scores={scores} setScores={value=>setScoreOverride({teamId:selectedTeam,revision:currentEval?.revision??0,value})} locked={selectedEvent?.evaluation_state==="LOCKED"||selectedEvent?.evaluation_state==="CLOSED"} onSaved={()=>{void qc.invalidateQueries({queryKey:["mine",activeEventId]});void qc.invalidateQueries({queryKey:["teams",activeEventId]});setNotice("Evaluation saved.")}}/>:<div style={{textAlign:"center",padding:"55px 15px"}}><div className="brand-mark" style={{margin:"0 auto 17px"}}><ClipboardList size={18}/></div><h2>Select a team to begin</h2><p className="subtle">Your marks and notes remain private to you.</p></div>}</section>
      </div>}
    </main>
  </div>;
}

function pageTitle(tab:string,admin:boolean){if(admin)return ({overview:"Good work starts with a clear view.",events:"Your events",teams:"Teams & projects",evaluators:"Evaluator access",criteria:"Scoring criteria",results:"Results & ranking",security:"Account security"} as Record<string,string>)[tab];return tab==="evaluate"?"Every perspective matters.":"Welcome back.";}
function pageSubtitle(tab:string,admin:boolean){if(admin)return ({overview:"A live pulse on events, teams, and judging progress.",events:"Create events and control evaluation windows.",teams:"Keep team details ready for the judging panel.",evaluators:"Manage the people trusted to judge.",criteria:"Define the event rubric before judging begins.",results:"Scores update as submitted evaluations change.",security:"Protect administrator access with MFA."} as Record<string,string>)[tab];return tab==="evaluate"?"Select a team and record your assessment with care.":"Your assigned events and recent evaluations at a glance.";}

function AdminOverview({data,events,onOpen}:{data?:Record<string,unknown>;events:EventItem[];onOpen:()=>void}){
  const stats=[["Total events",data?.total_events??events.length,"Across your platform"],["Active events",data?.active_events??0,"Ready for judging"],["Teams",data?.total_teams??0,"Across all events"],["Evaluators",data?.total_evaluators??0,"Active accounts"]];
  return <><div className="grid stats">{stats.map(([label,value,note])=><div className="card" key={String(label)}><div className="stat-label">{String(label)}</div><div className="stat-value">{String(value)}</div><div className="stat-note">{String(note)}</div></div>)}</div><div className="grid two"><section className="card"><div className="row"><div><h2>Event activity</h2><p className="subtle">Current state across your judging calendar.</p></div><button className="btn btn-small" onClick={onOpen}>Manage events <ArrowRight size={13}/></button></div>{events.slice(0,5).map(e=><div className="event-row" key={e.id}><div><strong>{e.name}</strong><div className="subtle" style={{marginTop:5}}>{e.lifecycle_state}</div></div><span className={`badge ${e.evaluation_state==="OPEN"?"badge-open":e.evaluation_state==="LOCKED"?"badge-locked":""}`}>{e.evaluation_state}</span></div>)}{!events.length&&<Empty label="No events yet. Create your first event."/>}</section><section className="card"><h2>Judging progress</h2><p className="subtle">Submitted marks are stored safely in the event record.</p><div style={{display:"flex",alignItems:"baseline",gap:8,margin:"24px 0 8px"}}><strong style={{fontSize:35}}>{String(data?.completion_percent??0)}%</strong><span className="subtle">complete</span></div><Progress value={Number(data?.completion_percent??0)}/><div className="row" style={{marginTop:17}}><span className="subtle">Submitted</span><strong>{String(data?.submitted_evaluations??0)}</strong></div><div className="row" style={{marginTop:9}}><span className="subtle">Pending</span><strong>{String(data?.pending_evaluations??0)}</strong></div></section></div></>;
}

function AdminEvents({events,onCreate,onChange,onSetupCriteria}:{events:EventItem[];onCreate:(b:unknown)=>Promise<unknown>;onChange:(id:string,a:string)=>Promise<void>;onSetupCriteria:(id:string)=>Promise<void>}){
  const [name,setName]=useState("");const [description,setDescription]=useState("");const [busy,setBusy]=useState(false);const [err,setErr]=useState("");
  const submit=async(e:FormEvent)=>{e.preventDefault();setBusy(true);setErr("");try{await onCreate({name,description});setName("");setDescription("")}catch(x){setErr((x as Error).message)}finally{setBusy(false)}};
  return <div className="grid two"><section className="card"><h2>Create an event</h2><p className="subtle">Start with a name and description; teams and rubric can be added next.</p>{err&&<div className="notice error">{err}</div>}<form onSubmit={submit}><div className="field"><label htmlFor="event-name">Event name</label><input id="event-name" className="input" value={name} onChange={e=>setName(e.target.value)} required minLength={2}/></div><div className="field"><label htmlFor="event-description">Description</label><textarea id="event-description" className="textarea" value={description} onChange={e=>setDescription(e.target.value)}/></div><button className="btn btn-primary" disabled={busy}><Plus size={14}/> Create event</button></form></section><section className="card"><div className="row"><div><h2>Event setup</h2><p className="subtle">Activate an event, publish criteria, then open judging.</p></div><Flag size={18} color="#3158d6"/></div>{events.map(e=><div className="event-row" key={e.id}><div><strong>{e.name}</strong><div style={{display:"flex",gap:7,marginTop:6}}><span className="badge">{e.lifecycle_state}</span><span className={`badge ${e.evaluation_state==="OPEN"?"badge-open":e.evaluation_state==="LOCKED"?"badge-locked":""}`}>{e.evaluation_state}</span></div></div><div className="toolbar">{!e.criteria_configured&&<button className="btn btn-small" onClick={()=>void onSetupCriteria(e.id)}>Publish starter rubric</button>}{e.lifecycle_state==="DRAFT"&&<button className="btn btn-small" onClick={()=>void onChange(e.id,"activate")}>Activate</button>}{e.evaluation_state!=="OPEN"&&e.lifecycle_state==="ACTIVE"&&<button className="btn btn-small btn-primary" onClick={()=>void onChange(e.id,"open-evaluations")}>Open judging</button>}{e.evaluation_state==="OPEN"&&<button className="btn btn-small" onClick={()=>void onChange(e.id,"lock")}>Lock</button>}</div></div>)}{!events.length&&<Empty label="Your created events will appear here."/>}</section></div>;
}

function AdminTeams({eventId,teams,onCreate,onImport}:{eventId:string;teams:TeamItem[];onCreate:(b:unknown)=>Promise<unknown>;onImport:(f:File)=>Promise<unknown>}){
  const [code,setCode]=useState("");const [name,setName]=useState("");const [title,setTitle]=useState("");const [err,setErr]=useState("");
  const add=async(e:FormEvent)=>{e.preventDefault();setErr("");try{await onCreate({team_code:code,name,project_title:title});setCode("");setName("");setTitle("")}catch(x){setErr((x as Error).message)}};
  return <div className="grid two"><section className="card"><h2>Add a team</h2><p className="subtle">A team belongs to the selected event.</p>{!eventId&&<div className="notice">Choose an event in the event selector above first.</div>}{err&&<div className="notice error">{err}</div>}<form onSubmit={add}><div className="field"><label>Team ID</label><input className="input" value={code} onChange={e=>setCode(e.target.value)} required/></div><div className="field"><label>Team name</label><input className="input" value={name} onChange={e=>setName(e.target.value)} required/></div><div className="field"><label>Project title</label><input className="input" value={title} onChange={e=>setTitle(e.target.value)}/></div><button className="btn btn-primary" disabled={!eventId}><Plus size={14}/> Add team</button></form><hr style={{border:0,borderTop:"1px solid var(--line)",margin:"22px 0"}}/><h3>Import from Excel</h3><p className="subtle">Use columns <code>team_code</code>, <code>name</code>, <code>project_title</code>, and <code>project_description</code>.</p><input type="file" accept=".xlsx" disabled={!eventId} onChange={async e=>{const f=e.target.files?.[0];if(f)try{const result=await onImport(f) as {created:number;errors?:{row:number;error:string}[]};setErr(result.errors?.length?result.errors.map(x=>`Row ${x.row}: ${x.error}`).join(" · "):`Imported ${result.created} teams.`)}catch(x){setErr((x as Error).message)}}}/></section><section className="card"><div className="row"><div><h2>Event teams</h2><p className="subtle">{teams.length} teams in this event.</p></div><Users size={19} color="#3158d6"/></div><div className="table-wrap"><table className="table"><thead><tr><th>Team ID</th><th>Team</th><th>Project</th></tr></thead><tbody>{teams.map(t=><tr key={t.id}><td><span className="team-code">{t.team_code}</span></td><td><strong>{t.name}</strong></td><td>{t.project_title||"—"}</td></tr>)}</tbody></table></div>{!eventId&&<Empty label="Select an event to view teams."/>}</section></div>;
}

function AdminEvaluators({eventId,onCreate,onReload}:{eventId:string;onCreate:(b:unknown)=>Promise<unknown>;onReload:()=>void}){
  const q=useQuery({queryKey:["evaluators"],queryFn:()=>json<{id:string;evaluator_code:string;username:string;display_name:string;is_active:boolean}[]>("/api/v1/admin/evaluators")});
  const [name,setName]=useState("");const [password,setPassword]=useState("");const [credential,setCredential]=useState("");const [err,setErr]=useState("");
  const submit=async(e:FormEvent)=>{e.preventDefault();setErr("");try{const result=await onCreate({display_name:name,password,event_ids:eventId?[eventId]:[]}) as {username:string;evaluator_code:string};const share=`${result.username} · ${password}`;setCredential(share);setName("");setPassword("");await q.refetch();onReload()}catch(x){setErr((x as Error).message)}};
  return <div className="grid two"><section className="card"><h2>Create an evaluator</h2><p className="subtle">Use their name and a password they can remember. Their name is their sign-in ID.</p>{!eventId&&<div className="notice">Choose an event above to grant membership during account creation.</div>}{err&&<div className="notice error">{err}</div>}{credential&&<div className="notice success"><strong>Share this sign-in once and save it:</strong><br/><code>{credential}</code><button className="btn btn-small" style={{marginLeft:10}} onClick={()=>navigator.clipboard.writeText(credential)}>Copy</button><button className="btn btn-small" style={{marginLeft:4}} onClick={()=>setCredential("")}>Dismiss</button></div>}<form onSubmit={submit}><div className="field"><label>Full name (sign-in name)</label><input className="input" value={name} onChange={e=>setName(e.target.value)} required/></div><div className="field"><label>Password</label><input className="input" type="password" autoComplete="new-password" minLength={14} pattern="(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[^A-Za-z0-9]).{14,}" value={password} onChange={e=>setPassword(e.target.value)} required/><small className="subtle">14+ characters with upper, lower, number, and symbol.</small></div><button className="btn btn-primary" disabled={!eventId}><Plus size={14}/> Create and assign</button></form></section><section className="card"><h2>Evaluator accounts</h2><p className="subtle">Active status and sign-in names.</p>{(q.data??[]).map(e=><div className="event-row" key={e.id}><div><strong>{e.display_name}</strong><div className="subtle" style={{marginTop:4}}>{e.username} · {e.evaluator_code}</div></div><span className={`badge ${e.is_active?"badge-open":"badge-locked"}`}>{e.is_active?"Active":"Disabled"}</span></div>)}{!q.data?.length&&<Empty label="No evaluator accounts yet."/>}</section></div>;
}

function CriteriaManager({event,onPublish}:{event?:EventItem;onPublish:(criteria:typeof starterCriteria)=>Promise<void>}){
  const current=useQuery({queryKey:["criteria",event?.id],queryFn:()=>json<Criterion[]>(`/api/v1/events/${event?.id}/criteria`),enabled:!!event?.id});
  const [rowsDraft,setRowsDraft]=useState<typeof starterCriteria|null>(null);
  const publishedRows=current.data?.length?current.data.map((c,i)=>({key:c.key,name:c.name,description:c.description,max_score:c.max_score,decimal_places:c.decimal_places,required:c.required,enabled:true,display_order:i})):undefined;
  const rows=rowsDraft??publishedRows??starterCriteria;
  const setRows=(next:typeof starterCriteria)=>setRowsDraft(next);
  const [error,setError]=useState("");const total=rows.reduce((s,r)=>s+(Number(r.max_score)||0),0);
  return <div className="card"><div className="row"><div><h2>{event?.name??"Event rubric"}</h2><p className="subtle">Published versions are immutable. A new rubric can be published before the first evaluation record.</p></div><span className="badge">Max total {total}</span></div>{!event&&<div className="notice">Choose an event in the event selector above.</div>}{error&&<div className="notice error">{error}</div>}{rows.map((row,index)=><div className="criterion" key={row.key}><div><div className="field"><label htmlFor={`criterion-${index}`}>Criterion</label><input id={`criterion-${index}`} className="input" value={row.name} onChange={e=>setRows(rows.map((r,i)=>i===index?{...r,name:e.target.value,key:e.target.value.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")}:r))}/></div><div className="field"><label>Description</label><input className="input" value={row.description} onChange={e=>setRows(rows.map((r,i)=>i===index?{...r,description:e.target.value}:r))}/></div></div><div><label className="field"><span>Maximum points</span><input className="input score-input" type="number" min="0.01" max="10000" step="0.01" value={row.max_score} onChange={e=>setRows(rows.map((r,i)=>i===index?{...r,max_score:e.target.value}:r))}/></label><label className="field"><span>Decimal places</span><select className="select" value={row.decimal_places} onChange={e=>setRows(rows.map((r,i)=>i===index?{...r,decimal_places:Number(e.target.value)}:r))}><option value={0}>Whole marks</option><option value={1}>1 decimal</option><option value={2}>2 decimals</option></select></label></div></div>)}<div className="toolbar" style={{marginTop:18}}><button className="btn" onClick={()=>setRows([...rows,{key:`criterion-${rows.length+1}`,name:"New criterion",description:"",max_score:"10",decimal_places:0,required:true,enabled:true,display_order:rows.length}])}><Plus size={14}/> Add criterion</button><button className="btn btn-primary" disabled={!event||!rows.length||total>10000} onClick={async()=>{setError("");try{await onPublish(rows)}catch(e){setError((e as Error).message)}}}>Publish rubric</button></div></div>;
}

function MfaSetup(){
  const status=useQuery({queryKey:["mfa-status"],queryFn:()=>json<{enabled:boolean}>("/api/v1/admin/auth/mfa/status")});
  const [secret,setSecret]=useState("");const [code,setCode]=useState("");const [message,setMessage]=useState("");
  const setup=async()=>{try{const x=await json<{secret:string;otpauth_uri:string}>("/api/v1/admin/auth/mfa/setup",{method:"POST"});setSecret(x.secret);setMessage("Add this key to your authenticator, then verify a current code.")}catch(e){setMessage((e as Error).message)}};
  const confirm=async()=>{try{await json(`/api/v1/admin/auth/mfa/confirm?code=${encodeURIComponent(code)}`,{method:"POST"});setSecret("");setMessage("Authenticator verified and enabled.");await status.refetch()}catch(e){setMessage((e as Error).message)}};
  return <div className="card" style={{maxWidth:720}}><div className="row"><div><h2>Administrator multi-factor authentication</h2><p className="subtle">Use a TOTP authenticator to protect administrator sign-in.</p></div><span className={`badge ${status.data?.enabled?"badge-open":"badge-locked"}`}>{status.data?.enabled?"Enabled":"Not enabled"}</span></div>{message&&<div className="notice">{message}</div>}{secret&&<><div className="field"><label>One-time setup key</label><code className="notice">{secret}</code></div><div className="field"><label>Authenticator code</label><input className="input" inputMode="numeric" value={code} onChange={e=>setCode(e.target.value)} maxLength={8}/></div><button className="btn btn-primary" onClick={()=>void confirm()}>Verify and enable</button></>}{!secret&&<button className="btn btn-primary" onClick={()=>void setup()} disabled={status.data?.enabled}>Set up authenticator</button>}<p className="subtle" style={{marginTop:14}}>The setup key is displayed once. Store it only in your authenticator app.</p></div>;
}

function Results({event,data,refresh}:{event?:EventItem;data?:{items:BoardRow[];updated_at:string};refresh:()=>void}){
  const [err,setErr]=useState("");
  const exportNow=async()=>{try{const res=await fetch(`${API}/api/v1/admin/events/${event?.id}/export`,{method:"POST",credentials:"include",headers:{"X-CSRF-Token":await csrfForRequest()}});if(!res.ok)throw new Error("Export failed");const blob=await res.blob();const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download=`${event?.name??"event"}-results.xlsx`;a.click();URL.revokeObjectURL(url)}catch(e){setErr((e as Error).message)}};
  return <section className="card"><div className="row"><div><h2>{event?.name??"Event leaderboard"}</h2><p className="subtle">Submitted evaluations only · ties share rank · refreshed {data?.updated_at?new Date(data.updated_at).toLocaleTimeString():"—"}</p></div><div className="toolbar"><button className="btn" onClick={refresh}><RefreshCw size={14}/> Refresh</button><button className="btn btn-primary" onClick={()=>void exportNow()}><Download size={14}/> Excel</button></div></div>{err&&<div className="notice error">{err}</div>}<div className="table-wrap"><table className="table"><thead><tr><th>Rank</th><th>Team ID</th><th>Team</th><th>Evaluations</th><th>Average score</th></tr></thead><tbody>{(data?.items??[]).map(row=><tr key={row.team_id}><td><span className="badge">#{row.rank}</span></td><td className="team-code">{row.team_code}</td><td><strong>{row.team_name}</strong></td><td>{row.evaluation_count}</td><td><strong>{row.average_score??"—"}</strong></td></tr>)}</tbody></table></div>{!event&&<Empty label="Choose an event to view its leaderboard."/>}</section>;
}

async function csrfForRequest(){const data=await json<{csrf_token:string}>("/api/v1/auth/csrf");setCsrf(data.csrf_token);return data.csrf_token;}

export function EvaluationForm({eventId,team,criteria,evaluation,scores,setScores,locked,onSaved}:{eventId:string;team?:TeamItem;criteria:Criterion[];evaluation?:Evaluation;scores:Record<string,{score:string;comment:string}>;setScores:(x:Record<string,{score:string;comment:string}>)=>void;locked:boolean;onSaved:()=>void}){
  const [busy,setBusy]=useState(false);const [err,setErr]=useState("");
  const total=criteria.reduce((sum,c)=>sum+Number(scores[c.id]?.score||0),0);
  const submit=async(isSubmit:boolean)=>{
    if(!team)return;setBusy(true);setErr("");
    try{
      const body={team_id:team.id,expected_revision:evaluation?.revision,scores:criteria.filter(c=>scores[c.id]?.score!=="").map(c=>({criterion_id:c.id,score:scores[c.id].score,comment:scores[c.id].comment??""}))};
      const path=isSubmit?`/api/v1/events/${eventId}/teams/${team.id}/submit`:`/api/v1/events/${eventId}/teams/${team.id}/my-evaluation`;
      await json(path,{method:isSubmit?"POST":"PUT",headers:{"Idempotency-Key":makeIdempotencyKey()},body:JSON.stringify(body)});onSaved();
    }catch(e){setErr((e as Error).message)}finally{setBusy(false)}
  };
  return <><div className="row"><div><div className="team-code">{team?.team_code}</div><h2 style={{marginTop:5}}>{team?.name}</h2><p className="subtle">{team?.project_title}</p></div><span className={`badge ${evaluation?.state==="SUBMITTED"?"badge-open":""}`}>{evaluation?.state??"NEW"}</span></div>
    <div className="notice">Score each criterion against its maximum. Your comments and marks are private to you.</div>
    {criteria.map(c=><div className="criterion" key={c.id}><div><strong>{c.name}</strong><div className="subtle" style={{marginTop:4}}>{c.description||"Maximum score"} · max {c.max_score}</div></div><input aria-label={`${c.name} score out of ${c.max_score}`} className="input score-input" type="number" min="0" max={c.max_score} step={10**(-c.decimal_places)} disabled={locked||criteria.length===0} value={scores[c.id]?.score??""} onChange={e=>setScores({...scores,[c.id]:{...scores[c.id],score:e.target.value}})}/><div className="field" style={{gridColumn:"1/-1",margin:"-4px 0 2px"}}><input className="input" aria-label={`${c.name} comment`} placeholder="Optional note for this criterion" maxLength={4000} disabled={locked} value={scores[c.id]?.comment??""} onChange={e=>setScores({...scores,[c.id]:{...scores[c.id],comment:e.target.value}})}/></div></div>)}
    <div className="row" style={{marginTop:15}}><span className="subtle">Evaluation total</span><strong style={{fontSize:22}}>{total.toFixed(2)}</strong></div>
    {err&&<div className="notice error" role="alert">{err}</div>}{locked&&<div className="notice error">This event is closed or locked. Score changes are disabled.</div>}
    <div className="toolbar" style={{marginTop:18}}><button className="btn" onClick={()=>void submit(false)} disabled={busy||locked}>{busy?"Saving…":"Save draft"}</button><button className="btn btn-primary" onClick={()=>void submit(true)} disabled={busy||locked||!criteria.length}><Check size={14}/> Submit evaluation</button></div>
  </>;
}

function EvaluatorOverview({data,events,onChoose}:{data?:Record<string,unknown>;events:EventItem[];onChoose:(id:string)=>void}){
  const recent=(data?.recent??[]) as {evaluation_id:string;team_name:string;state:string;updated_at:string}[];
  return <><div className="grid stats">{[["Assigned events",events.length,"Events you can judge"],["Submitted",data?.submitted??0,"Your completed reviews"],["Drafts",data?.drafts??0,"Ready to finish"],["Recent activity",recent.length,"Your latest updates"]].map(([a,b,c])=><div className="card" key={String(a)}><div className="stat-label">{String(a)}</div><div className="stat-value">{String(b)}</div><div className="stat-note">{String(c)}</div></div>)}</div><div className="grid two"><section className="card"><h2>Your events</h2><p className="subtle">Choose an event to see all its teams.</p>{events.map(e=><div className="event-row" key={e.id}><div><strong>{e.name}</strong><div className="subtle" style={{marginTop:5}}>{e.evaluation_state}</div></div><button className="btn btn-small btn-primary" onClick={()=>onChoose(e.id)}>Open event <ArrowRight size={13}/></button></div>)}{!events.length&&<Empty label="You have not been assigned to an event yet."/>}</section><section className="card"><h2>Recently evaluated</h2><p className="subtle">Your own recent activity.</p>{recent.map(r=><div className="event-row" key={r.evaluation_id}><div><strong>{r.team_name}</strong><div className="subtle">{new Date(r.updated_at).toLocaleString()}</div></div><span className="badge">{r.state}</span></div>)}{!recent.length&&<Empty label="Your evaluations will appear here."/>}</section></div></>;
}

function PasswordChange({user,onDone}:{user:User;onDone:()=>void}){
  const [old,setOld]=useState("");const [next,setNext]=useState("");const [error,setError]=useState("");
  return <main className="login-wrap"><section className="login-card"><div className="brand"><span className="brand-mark"><LockKeyhole size={17}/></span><span>evalu8</span></div><h1>Choose a new password</h1><p className="subtle">Your temporary credential must be replaced before you continue.</p>{error&&<div className="notice error">{error}</div>}<form onSubmit={async e=>{e.preventDefault();try{await json("/api/v1/auth/change-password",{method:"POST",body:JSON.stringify({current_password:old,new_password:next})});onDone()}catch(x){setError((x as Error).message)}}}><div className="field"><label>Temporary password</label><input className="input" type="password" autoComplete="current-password" value={old} onChange={e=>setOld(e.target.value)} required/></div><div className="field"><label>New password</label><input className="input" type="password" autoComplete="new-password" minLength={14} value={next} onChange={e=>setNext(e.target.value)} required/><small className="subtle">14+ characters with upper, lower, number, and symbol.</small></div><button className="btn btn-primary" style={{width:"100%"}}>Update password</button></form><p className="subtle" style={{marginTop:18}}>Signed in as {user.display_name}</p></section></main>;
}

function Empty({label}:{label:string}){return <div className="subtle" style={{textAlign:"center",padding:"27px 10px"}}>{label}</div>}
function Progress({value}:{value:number}){return <div role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100} style={{height:8,background:"#edf1f7",borderRadius:10,overflow:"hidden"}}><div style={{height:"100%",width:`${Math.max(0,Math.min(100,value))}%`,background:"linear-gradient(90deg,#3158d6,#5dc8a1)",borderRadius:10,transition:"width .3s"}}/></div>}

export default function Page(){return <Providers><AppView/></Providers>;}
