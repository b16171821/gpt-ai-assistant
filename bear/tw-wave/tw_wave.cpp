#include <cstdio>
#include <vector>
#include <algorithm>
#include <cmath>
using namespace std;
struct Stat{int n=0,w=0;double sum=0,stress=0,pos=0,neg=0; void add(double r,double s){n++;w+=r>0;sum+=r;stress+=s;if(r>0)pos+=r;else neg-=r;}};
struct Bar{int day,period,valid,env,mask,action;double o,h,l,c,adj,div,amount;};
struct Exit{int k=-1;double net=0,stress=0;};
int main(int argc,char**argv){
 if(argc!=3)return 1;FILE*in=fopen(argv[1],"r"),*out=fopen(argv[2],"w");if(!in||!out)return 2;
 int NS,P;if(fscanf(in,"%d%d",&NS,&P)!=2)return 3;
 fprintf(out,"code,pattern,env,target,stop,hold");
 for(auto p:{"full","train","validation","test"})for(auto k:{"n","wins","sum","stress","pos","neg"})fprintf(out,",%s_%s",p,k);
 fprintf(out,"\n");
 int targets[]={15,20,25,30,40},stops[]={4,6,8},holds[]={20,40,60};
 for(int s=0;s<NS;s++){
  int N;char code[32];fscanf(in,"%31s%d",code,&N);vector<Bar>b(N);
  for(auto&x:b)fscanf(in,"%d%d%d%d%d%d%lf%lf%lf%lf%lf%lf%lf",&x.day,&x.period,&x.valid,&x.env,&x.mask,&x.action,&x.o,&x.h,&x.l,&x.c,&x.adj,&x.div,&x.amount);
  for(int tgt:targets)for(int st:stops)for(int hold:holds){
   vector<Exit> exits(N);
   for(int i=0;i<N-1;i++){
    if(!b[i].mask||!b[i].valid||!b[i+1].valid||b[i].period==0)continue;
    int j=i+1;
    double entry=b[j].o,ref=b[i].c,top=ref*(1+st/100.),bottom=ref*(1-tgt/100.);
    if(b[j].h==b[j].l||entry<ref*.985||entry>ref*1.015||entry>=top||entry<=bottom)continue;
    // Entry is next open; do not enter across a split/unknown corporate action.
    if(b[j].action)continue;
    double dividends=0;int due=0; // 0 none; 1 stop; 2 target/time exit delayed by locked bar
    for(int k=j;k<N;k++){
     auto x=b[k];if(!x.valid||x.action)break;
     if(k>j)dividends+=x.div;
     double price=0;bool locked=x.h==x.l;
     if(due||k>=j+hold||x.o>=top)price=x.o;
     else if(x.o<=bottom)price=bottom;
     else if(x.h>=top)price=top; // conservative stop first when both barriers touched
     else if(x.l<=bottom)price=bottom;
     if(price>0 && locked){due=1;continue;}
     if(price>0){int days=max(1,x.day-b[j].day);
      // Round-trip commission/tax/slippage proxy; actual dividend cash; no leverage.
      double gross=100*(entry-price-dividends)/entry;
      double cost=.1425*(1+price/entry)+.3+.05*(1+price/entry)+6.*days/365.;
      double r=gross-cost;double stress=r-.4-3.*days/365.;
      exits[i]={k,r,stress};break;
     }
     // Incomplete last positions are excluded, not invented.
    }
   }
   for(int p=0;p<P;p++)for(int e=0;e<2;e++){
    Stat a[4];int busy=-1;
    for(int i=0;i<N-1;i++){
     if(i<=busy||!(b[i].mask&(1<<p))||(e==1&&!b[i].env))continue;
     auto x=exits[i];if(x.k<0)continue;busy=x.k;
     a[0].add(x.net,x.stress);int k=b[i].period;
     if(k>=1&&k==b[x.k].period)a[k].add(x.net,x.stress);
    }
    fprintf(out,"%s,%d,%d,%d,%d,%d",code,p,e,tgt,st,hold);
    for(auto x:a)fprintf(out,",%d,%d,%.7f,%.7f,%.7f,%.7f",x.n,x.w,x.sum,x.stress,x.pos,x.neg);
    fprintf(out,"\n");
   }
  }
 }
 fclose(in);fclose(out);
}
