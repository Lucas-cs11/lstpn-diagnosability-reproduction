#include <array>
#include <vector>
#include <string>
#include <iostream>
#include <fstream>
#include <algorithm>
#include <stdexcept>
#include "model.hpp"
// Independent absolute firing-time difference-constraint graph.
// Each edge u->v imposes x_v - x_u <= c. No DBM or reference paths are used.
struct Edge{int u,v,c;};
using Clock=std::array<int,NT>;
std::vector<Edge> edges;
std::vector<int> path;
std::vector<std::string> word;
long long expanded=0,rejected=0,terminal=0,observation_pruned=0;
std::ofstream out;
bool contains(const M& a,const M& b){for(int i=0;i<NP;++i)if(a[i]<b[i])return false;return true;}
bool enabled(const M& m,int t){return contains(m,trans[t].pre);}
bool feasible(int n){
 std::vector<int> d(n,0); // Super-source via zero distance to every vertex.
 for(int i=0;i<n;++i){
  bool change=false;
  for(auto e:edges)if(d[e.v]>d[e.u]+e.c){d[e.v]=d[e.u]+e.c;change=true;}
  if(!change)return true;
 }
 return false;
}
int shortest(int n,int source,int target){
 constexpr int inf=100000000;std::vector<int>d(n,inf);d[source]=0;
 for(int i=1;i<n;++i){
  bool change=false;
  for(auto e:edges)if(d[e.u]!=inf && d[e.v]>d[e.u]+e.c){d[e.v]=d[e.u]+e.c;change=true;}
  if(!change)break;
 }
 if(d[target]==inf)throw std::runtime_error("unbounded endpoint");
 return d[target];
}
void dfs(const M& m,const Clock& clock,bool fault){
 ++expanded;
 int k=path.size();
 if(contains(m,target)){
  ++terminal;out<<(fault?'F':'N')<<',';
  for(int i=0;i<k;++i){if(i)out<<' ';out<<path[i]+1;}
  out<<',';
  for(size_t i=0;i<word.size();++i){if(i)out<<' ';out<<word[i];}
  out<<','<<-shortest(k+1,k,0)<<','<<shortest(k+1,0,k)<<'\n';
  return;
 }
 bool urgent=false;
 for(int t=0;t<NT;++t)if(enabled(m,t)&&trans[t].immediate)urgent=true;
 for(int t=0;t<NT;++t){
  if(!enabled(m,t)||(urgent&&!trans[t].immediate))continue;
  if(clock[t]<0)throw std::runtime_error("enabled clock missing");
  bool obs=*trans[t].word!=0;
  if(obs&&word.size()==L){++observation_pruned;continue;}
  auto n=k+1;auto saved=edges.size();
  // Monotone firing times and diagnostic horizon.
  edges.push_back({n,k,0});edges.push_back({0,n,H});
  // Active timers cannot exceed their upper bound before the next firing.
  for(int u=0;u<NT;++u)if(enabled(m,u)){
   if(clock[u]<0)throw std::runtime_error("enabled clock missing");
   edges.push_back({clock[u],n,trans[u].hi});
  }
  // The fired timer must have reached its own lower bound.
  edges.push_back({n,clock[t],-trans[t].lo});
  if(!feasible(n+1)){++rejected;edges.resize(saved);continue;}
  M intermediate=m, next;
  for(int i=0;i<NP;++i){intermediate[i]-=trans[t].pre[i];next[i]=intermediate[i]+trans[t].post[i];}
  Clock c;c.fill(-1);
  for(int u=0;u<NT;++u)if(enabled(next,u)){
   bool persistent=u!=t&&enabled(m,u)&&enabled(intermediate,u);
   c[u]=persistent?clock[u]:n;
  }
  path.push_back(t);if(obs)word.emplace_back(trans[t].word);
  dfs(next,c,fault||trans[t].fault);
  if(obs)word.pop_back();path.pop_back();edges.resize(saved);
 }
}
// Targeted negative controls on prespecified sequences and claimed durations.
bool replay(const std::vector<int>& ids,int pin=-1){
 M m=initial;Clock c;c.fill(-1);for(int t=0;t<NT;++t)if(enabled(m,t))c[t]=0;
 edges.clear();int k=0,obs=0;
 for(int id:ids){
  int t=id-1;if(t<0||t>=NT||contains(m,target)||!enabled(m,t))return false;
  for(int u=0;u<NT;++u)if(enabled(m,u)&&trans[u].immediate&&!trans[t].immediate)return false;
  if(*trans[t].word&&++obs>L)return false;
  int n=k+1;
  edges.push_back({n,k,0});edges.push_back({0,n,H});
  for(int u=0;u<NT;++u)if(enabled(m,u))edges.push_back({c[u],n,trans[u].hi});
  edges.push_back({n,c[t],-trans[t].lo});
  M mid=m,next;
  for(int j=0;j<NP;++j){mid[j]-=trans[t].pre[j];next[j]=mid[j]+trans[t].post[j];}
  Clock nc;nc.fill(-1);
  for(int u=0;u<NT;++u)if(enabled(next,u))
   nc[u]=(u!=t&&enabled(m,u)&&enabled(mid,u))?c[u]:n;
  m=next;c=nc;k=n;
 }
 if(!contains(m,target))return false;
 if(pin>=0){edges.push_back({0,k,pin});edges.push_back({k,0,-pin});}
 return feasible(k+1);
}
int controls(){
 std::vector<int> n={1,2,1,2,5,6,5,7,8,9,10,11,6,15,16,7,8,9,10,12,13,14,5,6,7,8,9,10,11,15,16,17};
 std::vector<int> f={1,3,4,2,1,5,2,6,5,7,8,9,10,11,15,6,16,7,8,9,10,12,13,14,5,6,7,8,9,10,11,15,16,17};
 auto bad=f;bad[0]=3;
 bool ok=true;
 auto check=[&](const char* name,bool actual,bool expected){std::cout<<name<<" "<<(actual==expected?"PASS":"FAIL")<<"\n";ok &= actual==expected;};
 check("early_t17",replay({17}),false);
 check("disabled_initial_fault",replay(bad),false);
 check("normal_at_86.3",replay(n,863),true);
 check("fault_at_86.3",replay(f,863),true);
 check("normal_at_86.4",replay(n,864),false);
 check("fault_at_86.2",replay(f,862),false);
 edges={{0,1,5},{1,0,-6}};
 check("negative_cycle",feasible(2),false);
 return ok?0:1;
}
int main(int argc,char** argv){
 if(argc>1&&std::string(argv[1])=="--controls")return controls();

 out.open("paths_B.csv");
 out<<"class,seq1based,word,lo_ds,hi_ds\n";
 Clock c;c.fill(-1);for(int t=0;t<NT;++t)if(enabled(initial,t))c[t]=0;
 dfs(initial,c,false);
 out.flush();
 std::cout<<"expanded="<<expanded<<" rejected="<<rejected<<" terminal="<<terminal<<" observation_pruned="<<observation_pruned<<"\n";
}
