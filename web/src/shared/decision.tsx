import { useState } from 'react';
import { errorText } from '../api/client';
import { Button, Modal } from './components';
import './decision.css';

/** Reject dialog: a reason is required, and server errors (409 own submission, 404 out of scope …) stay inline. */
export function RejectDialog({title,subject,onConfirm,onClose}:{title:string;subject:string;onConfirm:(reason:string)=>Promise<void>;onClose:()=>void}){
 const [reason,setReason]=useState('');const [error,setError]=useState('');const [busy,setBusy]=useState(false);
 const submit=async()=>{
  const text=reason.trim();
  if(!text){setError('Enter a reason so the submitter knows what to fix.');return}
  if(text.length>300){setError('Keep the reason under 300 characters.');return}
  setBusy(true);setError('');
  try{await onConfirm(text)}catch(e){setError(errorText(e));setBusy(false)}
 };
 return <Modal title={title} onClose={onClose} footer={<><Button variant="secondary" onClick={onClose} disabled={busy}>Cancel</Button><Button variant="danger" form="reject-form" type="submit" disabled={busy}>{busy?'Rejecting…':'Reject'}</Button></>}>
  <form id="reject-form" className="decision-form" onSubmit={e=>{e.preventDefault();void submit()}}>
   <p>{subject}</p>
   <label>Reason (required)<textarea autoFocus required maxLength={300} rows={3} value={reason} onChange={e=>setReason(e.target.value)} placeholder="e.g. Receipt is blurry, please resend"/></label>
   {error&&<p role="alert" className="error-message">{error}</p>}
  </form>
 </Modal>;
}

/** The sentence shown when someone decided first (the server answers 200 with already=true). */
export function alreadyText(kind:'Expense'|'Visit',entity:{status:string;decidedByName?:string}){return `${kind} was already ${entity.status}${entity.decidedByName?` by ${entity.decidedByName}`:''}.`}
