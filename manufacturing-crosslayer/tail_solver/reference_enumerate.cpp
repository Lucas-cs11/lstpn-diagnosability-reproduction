// Independent STN edge-list checker: no DBM update or code reuse from subject.
// Closed difference constraints solved by queue relaxation. Full replay enumerates
// every successor independently and reconstructs every C4 leaf.
#include "model.hpp"
#include <vector>
#include <deque>
#include <algorithm>
#include <fstream>
#include <iostream>
#include <stdexcept>
using namespace std;
constexpr I infinity=1000000000000000LL;
struct Edge {int a,b; I w;}; // time[b] <= time[a]+w
struct STN{
 int n=1;vector<Edge> edges;
 void add(int a,int b,I w){edges.push_back({a,b,w});}
 vector<I> shortest(int source,bool reverse=false)const{
  vector<vector<pair<int,I>>> adj(n);
  for(auto x:edges)adj[reverse?x.b:x.a].push_back({reverse?x.a:x.b,x.w});
  vector<I>d(n,infinity);vector<int> count(n,0);vector<bool>queued(n,false);deque<int>q;
  if(source<0){for(int i=0;i<n;i++){q.push_back(i);d[i]=0;queued[i]=true;}}
  else{q.push_back(source);d[source]=0;queued[source]=true;}
  while(!q.empty()){
   int i=q.front();q.pop_front();queued[i]=false;
   for(auto [j,w]:adj[i])if(d[j]>d[i]+w){
     d[j]=d[i]+w;count[j]=count[i]+1;
     if(count[j]>=n)return {};
     if(!queued[j]){q.push_back(j);queued[j]=true;}
   }
  }
  return d;
 }
 bool valid()const{return !shortest(-1).empty();}
 pair<I,I> ext(int x)const{
  auto f=shortest(0),r=shortest(0,true);
  if(f.empty()||r.empty()||f[x]==infinity||r[x]==infinity)throw runtime_error("STN_EXTREMA");
  return {-r[x],f[x]};
 }
};
vector<int> wordpath;vector<bool>solo;vector<pair<I,I>> prefix;
uint64_t count_nodes=0,count_splits=0,count_rows=0,count_edges=0,count_bad=0;
ofstream file;
bool contains(const M& m,const M& pre){for(size_t i=0;i<m.size();i++)if(m[i]<pre[i])return false;return true;}
vector<int> all(const M&m){vector<int>out;for(int t=0;t<NT;t++)if(contains(m,ts[t].pre))out.push_back(t);return out;}
using Timer=array<int,NT>;
void output(int klass,const STN&s,int first){
 int end=s.n-1;
 auto b=s.ext(end);
 if(b.first<0||b.second>H)throw runtime_error("SUPPORT_HORIZON");
 int a=end;while(a>0&&solo[a-1])--a;
 auto p=prefix[a],f=first<0?pair<I,I>{-1,-1}:s.ext(first);
 file<<klass<<',';
 for(int j=0;j<end;j++){if(j)file<<' ';file<<wordpath[j];}
 file<<','<<b.first<<','<<b.second<<','<<a<<','<<p.first<<','<<p.second<<','<<f.first<<','<<f.second<<'\n';count_rows++;
}
void walk(const M&m,const Timer&act,const STN&s,int first) {
 if(++count_nodes>maxnodes)throw runtime_error("REFERENCE_NODE_CAP");
 if(find(completions.begin(),completions.end(),m)!=completions.end()){
  if(first<0){output(0,s,first);return;}
  auto b=s.ext(first);
  if(b.first<=Hpsi){STN x=s;x.add(0,first,Hpsi);if(x.valid())output(1,x,first);}
  if(b.second>Hpsi){STN x=s;x.add(first,0,-Hpsi);if(x.valid())output(0,x,first);}
  return;
 }
 auto enabled=all(m);if(enabled.empty())throw runtime_error("REFERENCE_DEADLOCK");
 bool imm=any_of(enabled.begin(),enabled.end(),[](int t){return ts[t].imm;});
 size_t nc=count_if(enabled.begin(),enabled.end(),[&](int t){return !imm||ts[t].imm;});
 count_splits+=nc-1;if(count_splits>maxsplits)throw runtime_error("REFERENCE_SPLIT_CAP");
 for(int t:enabled){
  if(imm&&!ts[t].imm)continue;
  count_edges++;
  STN x=s;int at=x.n++;if(x.n>MD)throw runtime_error("REFERENCE_DEPTH_CAP");
  x.add(at,at-1,0);if(ts[t].imm)x.add(at-1,at,0);
  for(int u:enabled)if(!ts[u].imm){
    if(act[u]<0)throw runtime_error("REFERENCE_ACTIVATION");
    x.add(act[u],at,ts[u].hi);
  }
  if(!ts[t].imm)x.add(at,act[t],-ts[t].lo);
  if(!x.valid()){count_bad++;continue;}
  M mid=m;for(int k=0;k<NP;k++)mid[k]-=ts[t].pre[k];
  M next=mid;for(int k=0;k<NP;k++){next[k]+=ts[t].post[k];if(next[k]<0||next[k]>kbound)throw runtime_error("REFERENCE_MARKING");}
  Timer a;a.fill(-1);
  for(int u:all(next))if(!ts[u].imm){
    bool persistent=u!=t&&act[u]>=0&&contains(mid,ts[u].pre);
    a[u]=persistent?act[u]:at;
  }
  wordpath.push_back(t);solo.push_back(enabled.size()==1&&!ts[t].fault&&(ts[t].imm||act[t]==at-1));
  prefix.push_back(x.ext(at));
  walk(next,a,x,first<0&&ts[t].fault?at:first);
  prefix.pop_back();solo.pop_back();wordpath.pop_back();
 }
}
int main(int argc,char**argv){
 if(argc!=2)return 2;file.open(argv[1]);if(!file)return 2;
 file<<"class,path,lo,hi,prefix_count,prefix_lo,prefix_hi,first_fault_lo,first_fault_hi\n";
 try{Timer a;a.fill(-1);for(int t:all(initial))if(!ts[t].imm)a[t]=0;STN s;prefix.push_back({0,0});walk(initial,a,s,-1);}
 catch(const std::exception&e){cerr<<e.what()<<" expanded="<<count_nodes<<"\n";return 3;}
 file.flush();if(!file)return 4;
 cout<<"complete=1 expanded="<<count_nodes<<" splits="<<count_splits<<" branches="<<count_edges<<" rejected="<<count_bad<<" records="<<count_rows<<"\n";
}
