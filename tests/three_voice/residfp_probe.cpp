// Synthetic test driver only. reSIDfp is linked from the installed GPL model.
// No Grand Prix Circuit music, foreign crack code, or external-input boost.
#include "SID.h"
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

static void u16(std::ofstream& f,unsigned x){ f.put(x&255);f.put((x>>8)&255); }
static void u32(std::ofstream& f,unsigned x){u16(f,x&65535);u16(f,x>>16);}
static void wav(const std::string& path,const std::vector<short>& pcm){
    std::ofstream f(path,std::ios::binary); f.write("RIFF",4);u32(f,36+2*pcm.size());
    f.write("WAVEfmt ",8);u32(f,16);u16(f,1);u16(f,1);u32(f,44100);u32(f,88200);
    u16(f,2);u16(f,16);f.write("data",4);u32(f,2*pcm.size());
    for(short x:pcm)u16(f,static_cast<unsigned short>(x));
}

static void run(const std::string& folder,const std::string& name,int width,
                bool constant,bool filterbits,bool ext0,bool silent,int mode){
    std::cerr<<name<<": construct\n";
    reSIDfp::SID sid;
    std::cerr<<name<<": model\n";
    sid.setChipModel(reSIDfp::MOS8580);
    sid.setSamplingParameters(1022730,reSIDfp::RESAMPLE,44100,20000);
    std::cerr<<name<<": setup\n";
    sid.reset(); sid.input(0); sid.enableFilter(true);
    for(int v=0;v<3;v++){
        unsigned freq=std::lround((440.+220*v)*16777216/1022730);
        unsigned pw=v==2?width:2000;
        sid.write(v*7,freq&255);sid.write(v*7+1,freq>>8);
        sid.write(v*7+2,pw&255);sid.write(v*7+3,pw>>8);
        sid.write(v*7+4,silent?0:0x41);sid.write(v*7+5,0);sid.write(v*7+6,silent?0:0xf0);
    }
    sid.write(0x15,7);sid.write(0x16,255);sid.write(0x17,ext0?8:0);
    std::vector<short> pcm;short buffer[128];long long clock=0;
    const int total=int(73.5*64*5);
    std::cerr<<name<<": clock\n";
    for(int i=0;i<total;i++){
        const int volume=std::lround(7.5+7.5*std::sin(2*3.14159265358979323846*(i%64)/64));
        sid.write(0x18,(filterbits?((volume>>1)<<4)|15:constant?15:volume)|mode);
        const long long end=std::llround((i+1)*1022730.0/(73.5*64));
        const int n=sid.clock(unsigned(end-clock),buffer);clock=end;
        if(i>=int(73.5*64))pcm.insert(pcm.end(),buffer,buffer+n);
    }
    wav(folder+"/"+name+".wav",pcm);
    double sum=0,sq=0;int peak=0;for(short x:pcm){sum+=x;sq+=double(x)*x;peak=std::max(peak,std::abs(int(x)));}
    const double mean=sum/pcm.size(),rms=std::sqrt(sq/pcm.size()-mean*mean);
    std::cout<<name<<" "<<pcm.size()<<" "<<rms<<" "<<peak<<"\n";
}

int main(int argc,char** argv){
    if(argc!=2)return 2;
    try{
        const std::string p=argv[1];
        run(p,"pulse-original-sine",450,false,false,false,false,0);
        run(p,"pulse-complement-sine",3646,false,false,false,false,0);
        run(p,"pulse-original-constant",450,true,false,false,false,0);
        run(p,"pulse-complement-constant",3646,true,false,false,false,0);
        run(p,"idle-volume",450,false,false,false,true,0);
        run(p,"idle-mode70-volume",450,false,false,false,true,0x70);
        run(p,"idle-filterbits",450,false,true,false,true,0);
        run(p,"idle-filterbits-ext0",450,false,true,true,true,0);
    }catch(const reSIDfp::SIDError& e){std::cerr<<e.getMessage()<<"\n";return 1;}
}
