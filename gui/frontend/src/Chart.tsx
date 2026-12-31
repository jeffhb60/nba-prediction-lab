import type { Matchup } from "./contracts";
import { signed } from "./logic";

// A native comparison graphic: no dynamic chart bundle or WebGL required.
export function EfficiencyChart({ matchup:m }:{matchup:Matchup}) {
  if(!m.away_form||!m.home_form)return null;
  const away=m.away_form, home=m.home_form;
  const rows=[["Offensive rating",away.offensive_rating,home.offensive_rating],
    ["Defensive rating",away.defensive_rating,home.defensive_rating],
    ["Net rating",away.net_rating,home.net_rating]] as const;
  const ratingMax=Math.ceil(Math.max(1,away.offensive_rating,home.offensive_rating,away.defensive_rating,home.defensive_rating)/10)*10;
  const netMax=Math.max(1,Math.ceil(Math.max(Math.abs(away.net_rating),Math.abs(home.net_rating))));
  return <div className="efficiency-graphic" role="img" aria-label="Offensive, defensive and net rating comparison chart">
    <div className="efficiency-key"><span><i/>{m.game.away.abbreviation}</span><span><i/>{m.game.home.abbreviation}</span></div>
    {rows.map(([label,a,h],i)=><div className="efficiency-metric" key={label}>
      <div className="efficiency-label"><strong>{label}</strong><span>{i===2?"±"+netMax:"0–"+ratingMax}</span></div>
      {[a,h].map((v,j)=><div key={j} className="efficiency-row"><span>{j===0?m.game.away.abbreviation:m.game.home.abbreviation}</span>
        <div className={"efficiency-track "+(i===2?"diverging":"")}><span className={j===0?"away-bar":"home-bar"} style={i===2?{width:Math.abs(v)/netMax*50+"%",left:(v<0?50-Math.abs(v)/netMax*50:50)+"%"}:{width:Math.max(0,v)/ratingMax*100+"%"}}/></div>
        <b>{i===2?signed(v):v.toFixed(1)}</b></div>)}
    </div>)}
  </div>;
}
