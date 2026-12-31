// Generic exact support enumeration for bounded, finite explicit uniform nets.
// No IDs, model parameters or expected outputs are hard-coded. Input is
// generated from the independently parsed canonical model.
#include "model.hpp"
#include <algorithm>
#include <iostream>
#include <fstream>
#include <vector>
#include <stdexcept>
#include <limits>
using namespace std;
constexpr I INF=1000000000000000LL;
struct DBM {
 int n=1; I d[MD][MD];
 DBM(){for(int i=0;i<MD;i++)for(int j=0;j<MD;j++)d[i][j]=i==j?0:INF;}
 void grow(){if(n>=MD)throw runtime_error("DEPTH_LIMIT");++n;}
 bool add(int i,int j,I b){
  if(d[i][j]<=b)return true;
  if(d[j][i]!=INF&&d[j][i]+b<0)return false;
  I a[MD],z[MD];for(int u=0;u<n;u++){a[u]=d[u][i];z[u]=d[j][u];}
  for(int u=0;u<n;u++)if(a[u]!=INF)for(int v=0;v<n;v++)if(z[v]!=INF)d[u][v]=min(d[u][v],a[u]+b+z[v]);
  return true;
 }
};
using C=std::array<int,NT>;
bool en(const M&m,int t){for(int i=0;i<NP;i++)if(m[i]<ts[t].pre[i])return false;return true;}
bool done(const M&m){return find(completions.begin(),completions.end(),m)!=completions.end();}
C active(const M&m){C e;e.fill(-1);for(int t=0;t<NT;t++)if(!ts[t].imm&&en(m,t))e[t]=0;return e;}
pair<M,C> step(const M&m,const C&e,int t,int k){
 M mid,z;for(int i=0;i<NP;i++){mid[i]=m[i]-ts[t].pre[i];z[i]=mid[i]+ts[t].post[i];if(z[i]<0||z[i]>kbound)throw runtime_error("MARKING_BOUND");}
 C a;a.fill(-1);for(int u=0;u<NT;u++)if(!ts[u].imm&&en(z,u))a[u]=(u!=t&&e[u]>=0&&en(mid,u))?e[u]:k;
 return {z,a};
}
bool advance(DBM&d,const M&m,const C&e,int t){
 int i=d.n-1,j=i+1;d.grow();if(!d.add(i,j,0))return false;
 if(ts[t].imm&&!d.add(j,i,0))return false;
 for(int u=0;u<NT;u++)if(e[u]>=0){
  if(!en(m,u)||ts[u].imm)throw runtime_error("CLOCK_BINDING");
  if(!d.add(j,e[u],ts[u].hi))return false;
 }
 if(!ts[t].imm){if(e[t]<0)throw runtime_error("CLOCK_MISSING");if(!d.add(e[t],j,-ts[t].lo))return false;}
 return true;
}
vector<int> seq;
vector<bool> eligible;
vector<pair<I,I>> times;
uint64_t expanded=0,branches=0,splits=0,rejected=0,records=0;
ofstream out;
void emit(int cl,const DBM&d,int ff){
 int n=int(seq.size());I lo=-d.d[0][n],hi=d.d[n][0];
 if(lo<0||hi==INF||hi>H)throw runtime_error("UNBOUNDED_OR_HORIZON");
 int p=n;while(p>0&&eligible[p-1])--p;
 // No fault transition can be part of the candidate suffix.
 // Prefix bound is recorded before suffix exploration, not conditioned on it.
 auto b=times[p];
 out<<cl<<',';for(size_t i=0;i<seq.size();i++){if(i)out<<' ';out<<seq[i];}
 out<<','<<lo<<','<<hi<<','<<p<<','<<b.first<<','<<b.second<<','<<(ff<0?-1:-d.d[0][ff])<<','<<(ff<0?-1:d.d[ff][0])<<'\n';++records;
}
void dfs(const M&m,const C&e,const DBM&d,int ff){
 if(++expanded>maxnodes)throw runtime_error("NODE_LIMIT");
 int k=d.n-1;
 if(done(m)){
  if(ff<0){emit(0,d,ff);return;}
  const I lo=-d.d[0][ff],hi=d.d[ff][0];
  if(lo<=Hpsi){DBM x=d;if(x.add(ff,0,Hpsi))emit(1,x,ff);}
  // Strict H0 is relaxed to its closed envelope only when some late fault
  // is feasible. Events exactly at Hpsi remain H1.
  if(hi>Hpsi){DBM x=d;if(x.add(0,ff,-Hpsi))emit(0,x,ff);}
  return;
 }
 vector<int>a,im;for(int t=0;t<NT;t++)if(en(m,t)){a.push_back(t);if(ts[t].imm)im.push_back(t);}
 if(a.empty())throw runtime_error("NONCOMPLETION_DEADLOCK");
 const vector<int>&choose=im.empty()?a:im;
 splits+=choose.size()-1;if(splits>maxsplits)throw runtime_error("SPLIT_LIMIT");
 for(int t:choose){
  ++branches;DBM x=d;
  if(!advance(x,m,e,t)){++rejected;continue;}
  auto [z,cl]=step(m,e,t,k+1);
  bool ok=a.size()==1&&!ts[t].fault&&(ts[t].imm||e[t]==k);
  seq.push_back(t);eligible.push_back(ok);
  times.push_back({-x.d[0][k+1],x.d[k+1][0]});
  dfs(z,cl,x,ff<0&&ts[t].fault?k+1:ff);
  times.pop_back();eligible.pop_back();seq.pop_back();
 }
}
int main(int argc,char**argv){
 if(argc!=2)return 2;
 out.open(argv[1]);if(!out)return 2;
 out<<"class,path,lo,hi,prefix_count,prefix_lo,prefix_hi,first_fault_lo,first_fault_hi\n";
 try{DBM d;times.push_back({0,0});dfs(initial,active(initial),d,-1);}
 catch(const exception&e){cerr<<e.what()<<" expanded="<<expanded<<" splits="<<splits<<" records="<<records<<"\n";return 3;}
 out.flush();if(!out)return 4;
 cout<<"complete=1 expanded="<<expanded<<" splits="<<splits<<" branches="<<branches<<" rejected="<<rejected<<" records="<<records<<"\n";
}
