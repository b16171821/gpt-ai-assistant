/* CPU simulation for the close-only century study. Input is produced by
   deep_bear.py from licensed/local data; no historic prices published. */
#include <cstdio>
#include <vector>
#include <algorithm>
#include <cmath>
using namespace std;
struct Stat{int n=0,w=0;double sum=0,pos=0,neg=0,worst=0;
 void add(double r){n++;w+=r>0;sum+=r;if(r>0)pos+=r;else neg-=r;worst=n==1?r:min(worst,r);}
};
int main(int argc,char**argv){
 if(argc!=3)return 1;
 FILE*f=fopen(argv[1],"r");FILE*out=fopen(argv[2],"w");if(!f||!out)return 2;
 int N,P,E,M,Ph; if(fscanf(f,"%d%d%d%d%d",&N,&P,&E,&M,&Ph)!=5)return 3;
 vector<double> price(N);vector<int> day(N),period(N),within(N);
 for(int i=0;i<N;i++)fscanf(f,"%lf%d%d%d",&price[i],&day[i],&period[i],&within[i]);
 vector<vector<int>> masks(P,vector<int>(N)),env(E,vector<int>(N)),ph(Ph,vector<int>(N));
 for(auto* m:{&masks,&env,&ph})for(auto& row:*m)for(int& x:row)fscanf(f,"%d",&x);
 fclose(f);
 int targets[]={15,20,25,30,40},stops[]={3,4,5,6},holds[]={5,10,20,40,60};
 struct Exit{int at;double net,stress;};
 int configs=100;
 vector<vector<Exit>> ex(configs,vector<Exit>(N,Exit{-1,0,0}));
 int ci=0;
 for(int target:targets)for(int stop:stops)for(int hold:holds){
  for(int j=0;j<N-1;j++){
   if(!within[j])continue;
   int limit=min(N-1,j+hold),k=j+1;
   // First observable close beyond a barrier, then execute at NEXT close.
   // At time limit or dataset end, close at the predefined mark.
   int at=limit;
   for(;k<limit;k++){double r=100*(1-price[k]/price[j]);if(r>=target||r<=-stop){at=k+1;break;}}
   double r=100*(1-price[at]/price[j])-.70-9.*max(1,day[at]-day[j])/365.;
   double stress=r-.50-3.*max(1,day[at]-day[j])/365.;
   ex[ci][j]={at,r,stress};
  }
  ci++;
 }
 fprintf(out,"pattern,env,entry,phase,target,stop,hold");
 for(auto p:{"full","train","validation","test"})for(auto k:{"n","wins","mean","stress","pf","worst"})fprintf(out,",%s_%s",p,k);
 fprintf(out,"\n");
 for(int p=0;p<P;p++)for(int e=0;e<E;e++)for(int m=0;m<M;m++)for(int h=0;h<Ph;h++){
  vector<pair<int,int>> candidates;
  for(int i=0;i<N-2;i++){
   if(!within[i]||!masks[p][i]||!env[e][i]||!ph[h][i])continue;
   int j=i+1;
   if(m==1){double rel=price[i+1]/price[i]-1;if(rel<0||rel>.03)continue;j=i+2;}
   if(j<N-1)candidates.push_back({i,j});
  }
  ci=0;
  for(int target:targets)for(int stop:stops)for(int hold:holds){
   Stat s[4],st[4];int busy=-1;
   for(auto [i,j]:candidates){
    if(i<=busy)continue;
    Exit x=ex[ci][j];if(x.at<0)continue;
    busy=x.at;s[0].add(x.net);st[0].add(x.stress);
    int k=period[i];if(k>=1&&k==period[x.at]){s[k].add(x.net);st[k].add(x.stress);}
   }
   fprintf(out,"%d,%d,%d,%d,%d,%d,%d",p,e,m,h,target,stop,hold);
   for(int k=0;k<4;k++){
    const Stat a=s[k],b=st[k];
    if(!a.n)fprintf(out,",0,0,,,,");
    else if(a.neg<=0)fprintf(out,",%d,%d,%.8f,%.8f,,%.8f",a.n,a.w,a.sum/a.n,b.sum/b.n,a.worst);
    else fprintf(out,",%d,%d,%.8f,%.8f,%.8f,%.8f",a.n,a.w,a.sum/a.n,b.sum/b.n,a.pos/a.neg,a.worst);
   }
   fprintf(out,"\n");ci++;
  }
 }
 fclose(out);
}
