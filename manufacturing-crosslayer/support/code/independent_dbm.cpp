/* Independent complete support history enumerator (incremental exact integer DBM).
   No B outputs used by enumeration. No timed discretization: constants only.
   All physically possible histories from finite structural graph, no L/H cut.
   An alternative replay mode consumes the frozen r=36.5 path list solely to
   extract new physical/observation properties; does not repeat that enumeration.
 */
#include <array>
#include <vector>
#include <string>
#include <sstream>
#include <iostream>
#include <fstream>
#include <algorithm>
#include <stdexcept>
#include <map>
#include <set>
#include "model.hpp"
constexpr int MAXV=64, INF=100000000;
struct DB {
 int n=1; int d[MAXV][MAXV];
 DB(){for(int i=0;i<MAXV;i++)for(int j=0;j<MAXV;j++)d[i][j]=(i==j?0:INF);}
 bool add(int i,int j,int c){ // x_i-x_j <= c
  if(d[i][j]<=c)return true;
  if(d[j][i]!=INF && d[j][i]+c<0)return false;
  int a[MAXV],b[MAXV];for(int u=0;u<n;u++){a[u]=d[u][i];b[u]=d[j][u];}
  for(int u=0;u<n;u++)if(a[u]!=INF)for(int v=0;v<n;v++)if(b[v]!=INF)d[u][v]=std::min(d[u][v],a[u]+c+b[v]);
  return true;
 }
 void extend(){if(n==MAXV)throw std::runtime_error("event variable cap");++n;}
};
using Clock=std::array<int,NT>;
std::vector<int> path;
std::vector<std::string> word;
std::ofstream out;
long long expanded=0,rejected=0,terminal=0,deadlock=0,nonunique_imm=0;
bool aenabled(const M& m,int i){for(int j=0;j<NP;j++)if(m[j]<trans[i].pre[j])return false;return true;}
bool complete(const M&m){for(int j=0;j<NP;j++)if(m[j]<target[j])return false;return true;}
Clock firstclock(){Clock x;x.fill(-1);for(int i=0;i<NT;i++)if(aenabled(initial,i))x[i]=0;return x;}
std::pair<M,Clock> updateA(const M&m,const Clock& e,int t,int step){
 M mid{},post{};for(int j=0;j<NP;j++){mid[j]=m[j]-trans[t].pre[j];post[j]=mid[j]+trans[t].post[j];}
 Clock x;x.fill(-1);for(int i=0;i<NT;i++)if(aenabled(post,i)){
  // Persistent iff old clock exists, not fired, and enabled in consume-marking.
  x[i]=(i!=t && e[i]>=0 && aenabled(mid,i))?e[i]:step;
 }
 return {post,x};
}
bool advance(DB &d,const M&m,const Clock&e,int t){
 int k=d.n-1;d.extend();int j=k+1;
 if(!d.add(k,j,0))return false; // event time monotonic
 // All enabled upper bounds; fired lower. No H bound => physical support.
 for(int u=0;u<NT;u++)if(e[u]>=0){
  if(!aenabled(m,u))throw std::runtime_error("clock mismatch");
  if(!d.add(j,e[u],trans[u].hi))return false;
 }
 return d.add(e[t],j,-trans[t].lo);
}
void emit(const M&m,const DB&d){
 ++terminal;int k=path.size();std::vector<int> loads;int ff=-1,slip=0,nload=0;
 for(int j=0;j<k;j++){if(path[j]==1){loads.push_back(j+1);nload++;}if(path[j]==2){if(ff!=-1)throw std::runtime_error("second fault");ff=j+1;slip=nload+1;}}
 if(loads.size()!=2||path.back()!=16)throw std::runtime_error("unexpected completion sequence");
 int lo=-d.d[0][k],hi=d.d[k][0];
 if(lo<0||hi==INF||d.d[loads[1]][loads[0]]==INF)throw std::runtime_error("unbounded support");
 out<<(ff<0?'N':'F')<<',';
 for(int j=0;j<k;j++){if(j)out<<' ';out<<path[j]+1;}out<<',';
 for(size_t i=0;i<word.size();i++){if(i)out<<' ';out<<word[i];}
 out<<','<<lo<<','<<hi<<','<<(ff<0?-1:d.d[ff][0])<<','<<(ff<0?-1:d.d[k][ff])<<','<<-d.d[0][loads[0]]<<','<<d.d[loads[0]][0]<<','<<-d.d[loads[0]][loads[1]]<<','<<d.d[loads[1]][loads[0]]<<','<<slip<<'\n';
}
void dfs(const M&m,const Clock&e,const DB&d){
 ++expanded;
 if(complete(m)){emit(m,d);return;}
 int ni=0,ne=0;for(int i=0;i<NT;i++)if(e[i]>=0){ne++;if(trans[i].immediate)ni++;}
 if(!ne){++deadlock;return;}
 if(ni>1)++nonunique_imm;
 for(int i=0;i<NT;i++)if(e[i]>=0 && (!ni||trans[i].immediate)){
  DB next=d;if(!advance(next,m,e,i)){++rejected;continue;}
  auto [post,x]=updateA(m,e,i,next.n-1);
  path.push_back(i);bool obs=*trans[i].word!=0;if(obs)word.emplace_back(trans[i].word);
  dfs(post,x,next);path.pop_back();if(obs)word.pop_back();
 }
}
void replay(std::string seq){
 M m=initial;Clock e=firstclock();DB d;path.clear();word.clear();
 std::istringstream ss(seq);int v;
 while(ss>>v){
  int t=v-1;if(t<0||t>=NT||complete(m)||e[t]<0)throw std::runtime_error("replay disabled");
  for(int j=0;j<NT;j++)if(e[j]>=0&&trans[j].immediate&&!trans[t].immediate)throw std::runtime_error("replay priority");
  if(!advance(d,m,e,t))throw std::runtime_error("replay infeasible");
  auto z=updateA(m,e,t,d.n-1);m=z.first;e=z.second;
  path.push_back(t);if(*trans[t].word)word.emplace_back(trans[t].word);
 }
 if(!complete(m))throw std::runtime_error("replay noncomplete");emit(m,d);
}
int main(int argc,char**argv){
 if(argc!=2 && argc!=3){std::cerr<<"usage: independent_dbm output.csv [frozen_path_seqs.txt]\n";return 2;}
 out.open(argv[1]);if(!out)return 2;
 out<<"class,seq1based,word,lo_ds,hi_ds,fault_hi_ds,postfault_hi_ds,d1_lo_ds,d1_hi_ds,d2_lo_ds,d2_hi_ds,slip_slot\n";
 if(argc==3){std::ifstream f(argv[2]);std::string s;while(std::getline(f,s)){if(!s.empty())replay(s);}}
 else {DB d;dfs(initial,firstclock(),d);}
 out.flush();
 std::cout<<"expanded="<<expanded<<" rejected="<<rejected<<" terminal="<<terminal<<" deadlock="<<deadlock<<" nonunique_imm="<<nonunique_imm<<" mode="<<(argc==3?"targeted_replay":"complete_physical_support")<<"\n";
 if(deadlock||nonunique_imm) return 1;
}
