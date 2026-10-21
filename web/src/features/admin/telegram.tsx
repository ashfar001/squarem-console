import { useState } from 'react';
import { Check, Copy, Send } from 'lucide-react';
import type { Person, TelegramCode } from '../../contracts';
import { actions, errorText, refreshWorkspace, useData } from '../../api';
import { Badge, Button, Modal, PageHeader, StatCard } from '../../shared';
import { expiryText } from '../visits/model';

async function copy(text:string){try{await navigator.clipboard.writeText(text);return true}catch{return false}}

function CopyButton({text,label}:{text:string;label:string}){
 const [state,setState]=useState<'idle'|'done'|'failed'>('idle');
 return <Button variant="secondary" aria-label={label} onClick={()=>{void copy(text).then(ok=>setState(ok?'done':'failed'))}}>{state==='done'?<Check size={14}/>:<Copy size={14}/>}{state==='done'?'Copied':state==='failed'?'Select and copy':'Copy'}</Button>;
}

/** Shows a fresh link code exactly once: the code only lives in this component's props, so closing it forgets it. */
export function LinkCodeDialog({person,code,onClose}:{person:Person;code:TelegramCode;onClose:()=>void}){
 return <Modal title={`Telegram link code for ${person.name}`} onClose={onClose} footer={<Button onClick={onClose}>Done</Button>}>
  <div className="tg-code-box">
   <p>Share this with {person.name} now. It works once, for 24 hours, and will not be shown again.</p>
   <div className="tg-row"><code className="tg-code" aria-label="Link code">{code.code}</code><CopyButton text={code.code} label="Copy link code"/></div>
   {code.link?<div className="tg-row"><a className="tg-link" href={code.link} target="_blank" rel="noopener noreferrer">{code.link}</a><CopyButton text={code.link} label="Copy Telegram link"/></div>:<p className="tg-muted">No bot username is configured, so there is no t.me link. They can send <code>/start {code.code}</code> to the bot instead.</p>}
   <small className="tg-muted">Expires {expiryText(code.expiresAt)} IST</small>
  </div>
 </Modal>;
}

export function UnlinkDialog({person,onClose,onDone}:{person:Person;onClose:()=>void;onDone:(text:string)=>void}){
 const [busy,setBusy]=useState(false);const [error,setError]=useState('');
 const go=async()=>{setBusy(true);setError('');try{const r=await actions.unlinkTelegram(person.id);await refreshWorkspace();onDone(r.unlinked?`Telegram unlinked for ${person.name}.`:`${person.name} was not linked.`)}catch(e){setError(errorText(e));setBusy(false)}};
 return <Modal title="Unlink Telegram?" onClose={onClose} footer={<><Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="danger" onClick={()=>{void go()}} disabled={busy}>{busy?'Unlinking…':'Unlink'}</Button></>}>
  {error&&<p role="alert" className="error-message">{error}</p>}
  <p>{person.name} will stop receiving Telegram messages and can no longer use the bot until you generate a new link code.</p>
 </Modal>;
}

const yesNo=(on:boolean)=><Badge tone={on?'success':'neutral'}>{on?'Yes':'No'}</Badge>;

export function TelegramPage({user}:{user:Person}){
 const data=useData();const status=data.telegram;
 const me=data.people.find(p=>p.id===user.id);const meLinked=!!me?.telegram?.linked;
 const [busy,setBusy]=useState(false);const [message,setMessage]=useState('');const [error,setError]=useState('');
 const test=async()=>{setBusy(true);setError('');setMessage('');try{const r=await actions.sendTelegramTest();await refreshWorkspace();setMessage(r.configured?'Test message queued. It should arrive in your Telegram chat within a few seconds.':'Test message queued, but the bot is not configured yet, so it will wait in the outbox.')}catch(e){setError(errorText(e))}finally{setBusy(false)}};
 return <>
  <PageHeader eyebrow="WORKSPACE / ADMINISTRATION" title="Telegram" description="The bot that lets your team log expenses and site visits from their phones."/>
  {!status?<section className="panel tg-panel"><h2>Status unavailable</h2><p className="tg-muted">The server did not send Telegram status. Reload the workspace and try again.</p></section>:<>
   {!status.configured&&<section className="panel tg-panel" role="status"><h2>The bot is not configured</h2>
    <p>Telegram is switched off until the server has a bot token. Create a bot with BotFather, then set these environment variables on the backend and restart it:</p>
    <ul className="tg-env"><li><code>TELEGRAM_BOT_TOKEN</code> the token BotFather gave you</li><li><code>TELEGRAM_BOT_USERNAME</code> the bot name without the @ (used for link codes)</li><li><code>TELEGRAM_WEBHOOK_SECRET</code> a long random string that protects the webhook</li></ul>
    <p className="tg-muted">Values are never shown here.</p></section>}
   <div className="metrics-grid tg-metrics">
    <StatCard label="Bot configured" value={yesNo(status.configured)} detail={status.configured?'Token present on the server':'Set the environment variables above'} icon={<Send size={17}/>}/>
    <StatCard label="Bot username" value={status.botUsername?`@${status.botUsername.replace(/^@/,'')}`:'Not set'} detail="Used in t.me link codes"/>
    <StatCard label="Webhook set" value={yesNo(status.webhookSet)} detail="Telegram delivers updates to the server"/>
    <StatCard label="Group linked" value={yesNo(status.groupLinked)} detail="Office group for summaries"/>
   </div>
   <section className="panel tg-panel"><h2>Outbox</h2>
    <div className="tg-outbox"><div><strong>{status.outbox.queued}</strong><span>Queued</span></div><div><strong>{status.outbox.sent}</strong><span>Sent</span></div><div className={status.outbox.failed?'tg-bad':''}><strong>{status.outbox.failed}</strong><span>Failed</span></div></div>
    <p className="tg-muted">Failed messages are retried automatically; a growing failed count usually means the token or webhook needs attention.</p></section>
   <section className="panel tg-panel"><h2>Send a test message</h2>
    <p>Sends a short message to your own linked Telegram chat to confirm the bot works.</p>
    {message&&<p role="status" className="tg-ok">{message}</p>}{error&&<p role="alert" className="error-message">{error}</p>}
    <Button onClick={()=>{void test()}} disabled={busy||!meLinked}><Send size={15}/>{busy?'Sending…':'Send test message'}</Button>
    {!meLinked&&<p className="tg-muted">Your own account is not linked to Telegram. Generate a link code for yourself on the People page, open it in Telegram, then come back.</p>}</section>
  </>}
 </>;
}
