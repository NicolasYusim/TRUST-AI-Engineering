// macOS Metal renderer. Pipe raw RGBA to FFmpeg. One row of camera parameters per frame.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <cstdio>
#include <vector>
int main(int argc, char **argv) {
  @autoreleasepool {
    if (argc != 4) return 2;
    int w=atoi(argv[1]), h=atoi(argv[2]);
    if(w<1 || h<1 || w>8192 || h>8192) return 2;
    id<MTLDevice> device=MTLCreateSystemDefaultDevice();
    if (!device) {fprintf(stderr,"Metal device unavailable\n");return 1;}
    NSError *error=nil;
    NSString *shader=[NSString stringWithContentsOfFile:[NSString stringWithUTF8String:argv[3]]
                                              encoding:NSUTF8StringEncoding error:&error];
    id<MTLLibrary> lib=[device newLibraryWithSource:shader options:nil error:&error];
    if(!lib){NSLog(@"%@",error);return 1;}
    auto pipe=[device newComputePipelineStateWithFunction:[lib newFunctionWithName:@"render"] error:&error];
    if(!pipe){NSLog(@"%@",error);return 1;}
    auto queue=[device newCommandQueue];
    auto buffer=[device newBufferWithLength:w*h*4 options:MTLResourceStorageModeShared];
    float p[14]={float(w),float(h)};
    while(scanf("%f%f%f%f%f%f%f%f%f%f%f%f",p+2,p+3,p+4,p+5,p+6,p+7,p+8,p+9,p+10,p+11,p+12,p+13)==12){
      @autoreleasepool {
        auto cb=[queue commandBuffer];
        auto enc=[cb computeCommandEncoder];
        [enc setComputePipelineState:pipe];
        [enc setBuffer:buffer offset:0 atIndex:0];
        [enc setBytes:p length:sizeof(p) atIndex:1];
        [enc dispatchThreads:MTLSizeMake(w,h,1) threadsPerThreadgroup:MTLSizeMake(16,8,1)];
        [enc endEncoding]; [cb commit]; [cb waitUntilCompleted];
        if(cb.error){NSLog(@"%@",cb.error);return 1;}
        if(fwrite(buffer.contents,4,w*h,stdout)!=w*h) return 1;
      }
    }
  }
}
