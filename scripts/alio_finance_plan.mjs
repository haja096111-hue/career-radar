// Pure helpers: never synthesize or enumerate guessed ALIO identifiers.
export function extractCodes(attributes){
 return [...new Set(attributes.flatMap(v=>[...String(v).matchAll(/(?<![A-Za-z0-9])C\d{4}(?![A-Za-z0-9])/g)].map(m=>m[0])))].sort();
}
export function checkCatalog(codes,expected){
 const distinct=[...new Set(codes)].sort();
 if(!Number.isInteger(expected)||expected<100||expected>1000||distinct.length!==expected||distinct.some(c=>!/^C\d{4}$/.test(c)))
  throw Error("incomplete official catalog: "+distinct.length+"/"+expected);
 return distinct;
}
export function planBatch(catalog,history,limit){
 const last=code=>{
  const r=history[code]||{};
  // An institution is unattempted until both report types have a recorded attempt.
  if(!r.balance?.attempted_at||!r.income?.attempted_at)return "";
  return [r.balance.attempted_at,r.income.attempted_at].sort()[0];
 };
 return [...new Set(catalog)].sort((a,b)=>last(a).localeCompare(last(b))||a.localeCompare(b)).slice(0,limit);
}
