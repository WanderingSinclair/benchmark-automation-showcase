"""Regenerate static report figures; no inference or network access."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT=Path(__file__).resolve().parents[1]
rows=json.loads((ROOT/'data/rubric_results.json').read_text())['rows']
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11})
fig,ax=plt.subplots(figsize=(11,5.6))
colors=['#294866','#3E8C83','#B58242']
for j,arm in enumerate('ABC'):
    y=[i+(j-1)*.23 for i in range(len(rows))]
    vals=[100*r[arm]/r['tasks'] for r in rows]
    ax.barh(y,vals,height=.21,color=colors[j],label={'A':'A: Original','B':'B: Prompt extension','C':'C: Inspection'}[arm])
    for yy,val,r in zip(y,vals,rows):ax.text(val+1,yy,f"{r[arm]}/{r['tasks']}",va='center',fontsize=9)
ax.set_yticks(range(len(rows)),[r['dataset'] for r in rows]); ax.invert_yaxis()
ax.set_xlim(0,110); ax.set_xticks([0,20,40,60,80,100]); ax.set_xlabel('Tasks with every candidate classified correctly (%)')
ax.set_title('General principles and inspection did not consistently beat the baseline',loc='left',pad=16,fontweight='bold')
ax.spines[['top','right']].set_visible(False); ax.legend(loc='lower right',frameon=False)
fig.text(.02,.02,'Historical summary totals; not independently reaggregated. Candidate counts differ across batches.',fontsize=9,color='#555555')
fig.tight_layout(rect=[0,.05,1,1]); fig.savefig(ROOT/'assets/rubric_results.png',dpi=170); plt.close(fig)

fig,ax=plt.subplots(figsize=(12,3.4)); ax.set_xlim(0,12); ax.set_ylim(0,3.4); ax.axis('off')
labels=[('Reviewed feedback','Human-approved source facts'),('Generate configuration','Model produces structured JSON'),('Validate and freeze','Trusted schema and compiler'),('Execute and verify','Real agent, stateful tools, trace')]
for i,(title,subtitle) in enumerate(labels):
    x=.1+i*3
    ax.add_patch(FancyBboxPatch((x,1.2),2.65,1.35,boxstyle='round,pad=0.07',facecolor='#EEF3F7',edgecolor='#294866'))
    ax.text(x+1.325,2.12,title,ha='center',va='center',fontsize=12,fontweight='bold',color='#203A52')
    ax.text(x+1.325,1.63,subtitle.replace(', ', ',\n'),ha='center',va='center',fontsize=9)
    if i<3:ax.annotate('',xy=(x+2.94,1.87),xytext=(x+2.75,1.87),arrowprops={'arrowstyle':'->','color':'#294866','lw':1.8})
ax.text(.1,3.0,'From feedback to an executable regression test',fontsize=17,fontweight='bold',color='#203A52')
ax.text(.1,.55,'The model fills a supported template. Tools, checks, and source approval remain engineered components.',fontsize=11,color='#555555')
fig.tight_layout(); fig.savefig(ROOT/'assets/pipeline.png',dpi=170);plt.close(fig)
print('Wrote both figures from public inputs.')
