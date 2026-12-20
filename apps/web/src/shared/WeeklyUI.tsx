import {useEffect,useRef,useState,type ReactNode,type ButtonHTMLAttributes} from 'react';
export function RepositoryAvatar({url,name}:{url:string|null;name:string}){
  const [failed,setFailed]=useState<string>();
  return url?.startsWith('https://avatars.githubusercontent.com/') && failed!==url
    ? <img className="gw-avatar" src={url} alt="" onError={()=>setFailed(url)} />
    : <div className="gw-avatar">{name[0]?.toUpperCase()}</div>;
}
export function Button({children,...props}:ButtonHTMLAttributes<HTMLButtonElement>){return <button type="button" {...props}>{children}</button>}
export function State({kind,title,children,retry}:{kind:'loading'|'empty'|'error';title:string;children?:ReactNode;retry?:()=>void}){return <section role={kind==='error'?'alert':'status'} aria-busy={kind==='loading'}><h3>{title}</h3>{children}{retry&&<Button onClick={retry}>重试</Button>}</section>}
export function Pagination({page,total,size=20,onChange}:{page:number;total:number;size?:number;onChange:(p:number)=>void}){const last=Math.max(1,Math.ceil(total/size));return <nav aria-label="分页"><Button disabled={page<=1} onClick={()=>onChange(page-1)}>上一页</Button><span>{page} / {last} · 共 {total} 条</span><Button disabled={page>=last} onClick={()=>onChange(page+1)}>下一页</Button></nav>}
export function Confirm({title,children,onCancel,onConfirm,busy=false,onDiscard,confirmLabel='确认',confirmDisabled=false}:{
  title:string;children:ReactNode;onCancel:()=>void;onConfirm:()=>void;busy?:boolean;
  onDiscard?:()=>void;confirmLabel?:string;confirmDisabled?:boolean;
}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const d=ref.current;d?.showModal();return()=>d?.close()},[]);
  return <dialog ref={ref} aria-label={title} onCancel={e=>{e.preventDefault();if(!busy)onCancel()}}>
    <h2>{title}</h2>{children}
    <footer>
      <Button disabled={busy} onClick={onCancel}>取消</Button>
      {onDiscard&&<Button disabled={busy} onClick={onDiscard}>放弃修改</Button>}
      <Button disabled={busy||confirmDisabled} onClick={onConfirm}>{busy?'处理中':confirmLabel}</Button>
    </footer>
  </dialog>;
}
export function Toast({message,kind='success',onClose}:{message:string;kind?:'success'|'warning'|'error';onClose:()=>void}){useEffect(()=>{const t=setTimeout(onClose,kind==='error'?3000:2000);return()=>clearTimeout(t)},[message,kind,onClose]);return <div role={kind==='error'?'alert':'status'} style={{position:'fixed',top:20,left:'50%',transform:'translateX(-50%)',zIndex:1000,padding:'12px 24px',background:'var(--surface,#fff)',border:'1px solid #aaa',borderRadius:8}}>{message}</div>}
export function Field({label,children}:{label:string;children:ReactNode}){return <label style={{display:'grid',gap:8}}>{label}{children}</label>}
export function SearchBox({value,onSearch}:{value:string;onSearch:(s:string)=>void}){const [draft,setDraft]=useState(value);useEffect(()=>setDraft(value),[value]);return <form onSubmit={e=>{e.preventDefault();onSearch(draft.trim())}}><input aria-label="搜索项目" value={draft} onChange={e=>setDraft(e.target.value)}/><Button type="submit">搜索</Button></form>}
