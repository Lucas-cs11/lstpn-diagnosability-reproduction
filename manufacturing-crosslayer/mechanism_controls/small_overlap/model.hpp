#pragma once
#include <array>
#include <cstdint>
constexpr int NP=6,NT=4,MD=11,NC=1;
using M=std::array<int,NP>;
using I=int64_t;
struct Tr {M pre,post; I lo,hi; bool imm,fault;};
constexpr std::array<Tr,NT> ts={{{{0,1,0,0,0,0},{0,0,0,0,0,1},19,29,false,false},{{0,0,1,0,0,0},{0,0,0,0,0,1},10,20,false,false},{{0,0,0,1,0,0},{0,1,0,0,0,0},0,0,true,true},{{0,0,0,1,0,0},{0,0,1,0,0,0},0,0,true,false}}};
constexpr M initial={0,0,0,1,0,0};
constexpr std::array<M,NC> completions={{{0,0,0,0,0,1}}};
constexpr I scale=10,Hpsi=10,H=90,B=80;
constexpr int kbound=1;
constexpr uint64_t maxnodes=96,maxsplits=96;
