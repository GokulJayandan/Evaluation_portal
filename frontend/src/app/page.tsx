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
  const [error, setError] = useState("");
  const submit = async (values: LoginForm) => {
    setError("");
    try {
      const payload = { ...values, otp: values.otp?.trim() || undefined };
      const result = await json<{user: User; csrf_token: string}>("/api/v1/auth/login", { method: "POST", body: JSON.stringify(payload) });
      const expectedRole = portal === "admin" ? "ADMIN" : "EVALUATOR";
      if (result.user.role !== expectedRole) {
        setCsrf(result.csrf_token);
        await json("/api/v1/auth/logout", { method: "POST" });
        setCsrf("");
        throw new Error(`This is not an ${portal === "admin" ? "administrator" : "evaluator"} account. Choose the ${portal === "admin" ? "evaluator" : "admin"} sign-in option.`);
      }
      setCsrf(result.csrf_token); onLogin(result.user, result.csrf_token);
    } catch (e) {
      const message = (e as Error).message;
      if (portal === "admin" && message === "Authenticator code required") {
        setOtpRequired(true);
        setError("Enter the current code from your authenticator app.");
      } else setError(message);
    }
  };
  const choosePortal = (next: "admin" | "evaluator") => { reset(blankLogin); setOtpRequired(false); setPortal(next); setError(""); };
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
    <button type="button" className="login-back" onClick={()=>{reset(blankLogin);setOtpRequired(false);setPortal(null);setError("");}}><ArrowLeft size={14}/> Choose a different workspace</button>
    <h1>{portal === "admin" ? "Administrator sign in" : "Evaluator sign in"}</h1><p className="subtle">{portal === "admin" ? "Manage your events and evaluation workspace." : "Sign in to review your assigned teams."}</p>
    {error && <div className="notice error" role="alert">{error}</div>}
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
    {id:"overview",label:"Overview",icon:<LayoutDashboard size={17}/>},{id:"events",label:"Events",icon:<Flag size={17}/>},{id:"teams",label:"Teams",icon:<Users size={17}/