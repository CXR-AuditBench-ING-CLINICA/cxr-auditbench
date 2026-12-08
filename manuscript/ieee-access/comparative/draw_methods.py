"""Render original vector diagrams. Diagram text documents implemented contracts."""
import sys
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

dest=Path(sys.argv[1]);dest.mkdir(exist_ok=True)
specs=[
("M1","Three-phase evaluation and evidence architecture",
 [["CONTROL AND ADMIT","Model + dataset registry\nCheckpoint and split identity\nExposure and reference scope"],
  ["EXECUTE AND ESTIMATE","Adapter + immutable observation keys\nScoring and patient-aware analysis\nNegative controls and uncertainty"],
  ["VERIFY AND DISSEMINATE","Manifest + evidence register\nModel audit cards and views\nEligible claims and portable locators"]],
 ["Protocol and checkpoint binding","Digest and scientific decision scope"]),
("M2","Two scoring routes on one benchmark frame",
 [["NATIVE CNN","PNG8 → crop → antialias\nDenseNet121 (MIMIC CH / NB)\nNative finding scores"],
  ["VISION–LANGUAGE","Q95 JPEG → model transforms\nCheXzero 1 / 10, MedCLIP,\nCXR-CLIP; image + text features"],
  ["COMMON OUTPUT","Fixed scores and native mapping\nAverage ten member outputs\nFive harmonized NIH findings"]],
 ["Common source image; different derivatives","Do not infer architectural superiority"]),
("M3","NIH official-test cohort and follow-up populations",
 [["INITIAL FRAME","25,596 official-test entries\n56 incompatible format\n10 duplicate exclusions"],
  ["ADMITTED FRAME","25,530 images / 2,792 patients\nRecorded AP and PA frontal views\nFrozen five-finding weak reference"],
  ["SECONDARY SUPPORT","Expert, prompt and marker subsets\nPatient-disjoint calibration split\nMatched AP/PA and annotated boxes"]],
 ["Digest and exclusion accounting","Each subset retains its own estimand"]),
("M4","Comparative observations and the bootstrap",
 [["PAIR BY IDENTITY","Join image and reference keys\nCheck label equality, patient partition\nPreserve model-specific input"],
  ["DRAW PATIENTS","One multiplicity per patient\nShared between compared systems\nImage-equal or patient-equal weight"],
  ["CHECK SUPPORT","Evaluate positive / negative groups\nCount finite replicates\nEstimate interval or mark insufficient"]],
 ["Permutation-invariant join","Resample whole patient clusters"]),
("M6","Integrity challenge with an independent anchor",
 [["TRUST ANCHOR","Trusted manifest SHA256\nExternal source and approval records\nClean & correctly permuted controls"],
  ["CONTROLLED FAULTS","Wrong key, mapping or artifact\nRights and lineage mismatches\nUnsupported or insufficient evidence"],
  ["RECORD OUTCOME","Detected, invalidly accepted,\nblocked clean, or inconclusive\nSeparate arithmetic oracle"]],
 ["Content hash is not independent truth","Do not count inconclusive as success"]),
("M7","Factors varied by limitation experiment",
 [["SAME REFERENCE","Prompts and score constructions\nCorner marker + opposite control\nMaintain fixed image where feasible"],
  ["ESTIMAND OR REFERENCE","Image or patient weights\nWeak vs expert on shared material\nProjection pairs matched within patient"],
  ["INTERPRET CONDITION","Deltas, uncertainty and support\nContextual restrictions\nNo causal or clinical leap"]],
 ["Bind contrast and denominator","Qualify the outcome by design"]),
("M8","Patient-disjoint calibration and selective prediction",
 [["FIT","1,117 patients\nScale scores on fitting set\nFit logistic + fit prevalence"],
  ["EVALUATE","1,675 different patients\nBrier / Brier skill\nReliability bin counts"],
  ["ACCEPT / DEFER","Retain equal-confidence ties\nMeasure achieved coverage\nRecord class-conditional loss"]],
 ["Same split across six systems","Evaluate fixed fits; refit is separate"]),
("M9","Controlled box attribution",
 [["IMAGE AND ROI","Transform radiologist box\ninto model pixel coordinates\nUse pinned classifier output"],
  ["SPATIAL CONTROL","Absolute input-gradient mass\nAll in-frame equal-area translations\nPointing, with ties preserved"],
  ["FIDELITY CONTROL","Reset final classifier, rerun\nCompare matched enrichment\nNo segmentation endpoint"]],
 ["Keep geometry and attribution fixed","Preserve zero-crossing intervals"]),
("M10","CEDIA execution and recovery",
 [["STAGE","Verified code and inputs\nPrivate persistent source storage\nNode-local bounded scratch"],
  ["EXECUTE","SLURM CPU / A100 GPU\nVerified dependency and device log\nSeparate nine/ten paths"],
  ["RECOVER","Check artifacts and exact job gates\nKeep failed and matched replay\nFreeze outputs by digest"]],
 ["No automatic runtime parity assumption","Account for cache and trial order"]),
("M11","Scientific evidence generation",
 [["MEASUREMENT","Point or null\nModel, cohort, reference and metric IDs\nProtocol and source digest"],
  ["EVIDENTIARY SUPPORT","CI, counts and support rules\nMeasured limitation or neutral evidence\nConditional external eligibility"],
  ["PRESENTATION","Hash-pinned aggregate manifest\nCards, inspector and exports\nPortable evidence-to-claim map"]],
 ["Retain original experiment identity","No composite safety score"]),
]
for code,title,cols,edges in specs:
    fig,ax=plt.subplots(figsize=(8.9,2.45))
    ax.set(xlim=(0,1),ylim=(0,1));ax.axis("off")
    ax.text(.02,.94,code+"  "+title,color="#15374b",fontsize=15,weight="bold",va="top")
    xys=[.02,.36,.70]
    for i,(heading,body) in enumerate(cols):
        x=xys[i]
        ax.add_patch(FancyBboxPatch((x,.21),.28,.53,boxstyle="round,pad=.007,rounding_size=.02",
            facecolor=("#e9f3f5","#f1f4ef","#f3edf3")[i],edgecolor="#607e89",lw=1))
        ax.text(x+.015,.64,heading,fontsize=9.5,color="#215061",weight="bold")
        ax.text(x+.015,.50,body,va="top",fontsize=9,linespacing=1.36,color="#172933")
        if i<2:ax.annotate("",(x+.337,.45),(x+.286,.45),arrowprops={"arrowstyle":"-|>","color":"#436777","lw":1.3})
    ax.text(.025,.07,"A. "+edges[0],fontsize=8,color="#41616d")
    ax.text(.52,.07,"B. "+edges[1],fontsize=8,color="#41616d")
    fig.subplots_adjust(left=.01,right=.99,top=.98,bottom=.03)
    for ext in ("pdf","svg","png"):fig.savefig(dest/f"{code}.{ext}",dpi=300)
    if code=="M4":
        for ext in ("pdf","svg","png"):fig.savefig(dest/f"M5.{ext}",dpi=300)
    plt.close(fig)

# M5 uses patient blocks and a repeated draw, rather than drawing the M4 flow twice.
fig,ax=plt.subplots(figsize=(8.9,2.9))
ax.axis("off");ax.set(xlim=(0,1),ylim=(0,1))
ax.text(.03,.96,"M5  Resample clusters and preserve multiplicities",va="top",fontsize=15,weight="bold",color="#15374b")
palette=["#b5d4da","#d4deba","#dfc4d8"]
for i,(name,n) in enumerate((("P1",3),("P2",1),("P3",2))):
    y=.71-i*.17
    ax.text(.04,y,name,va="center",weight="bold")
    for j in range(n):
        ax.add_patch(FancyBboxPatch((.10+.06*j,y-.055),.043,.108,boxstyle="round,pad=.004",fc=palette[i],ec="#4c6d7b"))
    ax.text(.302,y,"Draw "+("twice" if i==0 else "zero" if i==1 else "once"),va="center",fontsize=9)
ax.annotate("",(.62,.54),(.46,.54),arrowprops={"arrowstyle":"->","lw":1.8,"color":"#43717b"})
ax.text(.48,.71,"Example patient draw",fontsize=9,weight="bold")
for j,i in enumerate((0,0,2)):
    ax.add_patch(FancyBboxPatch((.65+.09*j,.49),.075,.11,boxstyle="round,pad=.004",fc=palette[i],ec="#4c6d7b"))
    ax.text(.69+.09*j,.542,"P"+str(i+1),ha="center",va="center",fontsize=8)
ax.text(.64,.34,"Apply the same draw to all models",fontsize=9,weight="bold")
ax.text(.64,.25,"If either class is absent, record an invalid replicate.",fontsize=8)
ax.text(.04,.09,"Patient-equal weighting uses 1/n within each original patient cluster before applying draw multiplicity.",fontsize=8)
for ext in ("pdf","svg","png"):fig.savefig(dest/f"M5.{ext}",dpi=300,bbox_inches="tight")
plt.close(fig)


def box(ax,x,y,w,h,title,detail,color="#e8f1f1",fs=8):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=.005,rounding_size=.014",
                                facecolor=color,edgecolor="#617e89",lw=.9))
    ax.text(x+.012,y+h-.035,title,ha="left",va="top",fontsize=fs,weight="bold",color="#183b4f")
    ax.text(x+.012,y+h-.11,detail,ha="left",va="top",fontsize=fs-.7,linespacing=1.16,color="#1b363e")
def arrow(ax,a,b):
    ax.annotate("",b,a,arrowprops=dict(arrowstyle="-|>",lw=1.1,color="#43717b"))
def write(fig,name):
    for ext in ("pdf","svg","png"):fig.savefig(dest/f"{name}.{ext}",dpi=300,bbox_inches="tight")
    plt.close(fig)

fig,ax=plt.subplots(figsize=(9.5,4.52))
ax.set(xlim=(0,1),ylim=(0,1));ax.axis("off")
ax.text(.02,.98,"M1  CXR-AuditBench: separate execution and evidence contracts",va="top",fontsize=15,weight="bold",color="#15374b")
lanes=[
("I. Eligibility and admission", "#e5f0f2", [
("Registry","Dataset release, eligible labels\nNative checkpoints + exposure"),
("Preparation","Ingress, pose and format audit\nCohort, map and protocol hashes"),
("Admission record","Compatible task and references\nDocumented custody and scope")]),
("II. Comparative measurement", "#edf2e7", [
("Pinned adapters","Native input transforms\nTensor audit and deterministic score"),
("Keyed records","Source image, patient, finding\nReference and configured score"),
("Statistical stage","Pair and resample patient clusters\nRecord effects and diagnostics")]),
("III. Claim and release evidence", "#f2eaf2", [
("Evidence register","Measurement, CI, sample support\nProvenance and decision eligibility"),
("Verifier and exports","Verified manifest\nCSV, plots, and relative pointers"),
("Research interface","Evidence inspector + cards\nClear unresolved conditions")])]
for c,(title,col,cells) in enumerate(lanes):
    x=.02+c*.335
    ax.text(x,.86,title,fontsize=9.5,weight="bold",color="#213e4f")
    for j,(title,detail) in enumerate(cells):
        y=.61-j*.215
        box(ax,x,y,.287,.17,title,detail,col)
        if j<2:arrow(ax,(x+.14,y-.002),(x+.14,y-.045))
arrow(ax,(.308,.267),(.344,.69))
arrow(ax,(.644,.267),(.679,.69))
ax.text(.033,.064,"Raw observations and weights remain under project custody",fontsize=8,color="#41616d")
ax.text(.608,.064,"Only aggregate, digest-bound evidence is exported",fontsize=8,color="#41616d")
write(fig,"M1")

fig,ax=plt.subplots(figsize=(9.6,4.1));ax.set(xlim=(0,1),ylim=(0,1));ax.axis("off")
ax.text(.02,.98,"M2  Route-specific architectures and common evaluation",va="top",fontsize=15,weight="bold",color="#15374b")
headers=(.02,.18,.50,.76)
for x,h in zip(headers,("Acquisition","Model configurations","Input to score","Common evaluation")):
    ax.text(x,.845,h,fontsize=9.3,weight="bold",color="#15374b")
box(ax,.02,.62,.126,.17,"PNG8","Native grayscale\nCrop, resize","#e8f1f1")
box(ax,.02,.29,.126,.19,"Q95 JPEG","Pinned derivative\nModel transforms","#edf2e7")
box(ax,.18,.62,.277,.17,"Supervised DenseNet121","XRV MIMIC CheXpert, XRV MIMIC NegBio\nImage encoder + native finding classifier","#e8f1f1")
box(ax,.18,.40,.277,.17,"CheXzero 1 / 10","Pinned CLIP image + text transformer\nBPE tokenization; positive vs negative text","#edf2e7")
box(ax,.18,.19,.277,.17,"Other vision--language systems","MedCLIP ResNet50 + BERT\nCXR-CLIP ResNet50 + clinical BERT","#edf2e7")
box(ax,.50,.62,.22,.17,"Native output","Finding score mapped to\ncompatible NIH label","#e8f1f1")
box(ax,.50,.40,.22,.17,"Prompt contrast","Per-member cosine softmax\nArithmetic mean after scoring","#edf2e7")
box(ax,.50,.19,.22,.17,"Configured score","MedCLIP raw similarity profile\nCXR-CLIP binary contrast","#edf2e7")
box(ax,.76,.40,.22,.20,"Same source frame","Five findings and references\nIdentical keyed observations\nShared patient clusters","#f2eaf2")
for y in (.705,.485,.275):
    arrow(ax,(.458,y),(.495,y));arrow(ax,(.722,y),(.754,.49))
arrow(ax,(.148,.704),(.175,.704));arrow(ax,(.148,.39),(.175,.483));arrow(ax,(.148,.38),(.175,.276))
ax.text(.02,.07,"Code availability does not establish checkpoint redistribution rights. Artifact permissions are tracked independently.",fontsize=8,color="#41616d")
write(fig,"M2")
