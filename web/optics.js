// The interactive lens and the offline renderer share the same material functions.
import source from '../media/studio/optics.metal?raw'

const fragment = source.split('// BEGIN CAMERA')[1].split('// END CAMERA')[0]
const poses=[
  [.72,.41,3.62,.36,0,0,0],
  [.61,.36,4.35,.40,-.05,0,1],
  [.87,.51,3.92,.29,0,0,0],
  [0,1.54,3.16,.20,-.02,0,0]
]

export function lens(canvas){
  const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,powerPreference:"low-power"})
  if(!gl)throw Error('WebGL unavailable')
  const program=gl.createProgram()
  const add=(kind,body)=>{
    const shader=gl.createShader(kind)
    gl.shaderSource(shader,'#version 300 es\nprecision highp float;\n'+body)
    gl.compileShader(shader)
    if(!gl.getShaderParameter(shader,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(shader))
    gl.attachShader(program,shader)
    gl.deleteShader(shader)
  }
  add(gl.VERTEX_SHADER,`void main(){
    vec2 p=vec2(float((gl_VertexID<<1)&2),float(gl_VertexID&2));
    gl_Position=vec4(p*2.-1.,0.,1.);
  }`)
  add(gl.FRAGMENT_SHADER,`uniform float params[14]; out vec4 pixel;
    #define float3 vec3
    #define float2 vec2
    #define atan2 atan
    float saturate(float x){return clamp(x,0.,1.);}
    `+fragment+`
    void main(){
      vec2 uv=(gl_FragCoord.xy-vec2(params[0],params[1])*.5)/params[1];
      vec3 c=camera(uv,params);
      c=pow(c/(c+.83),vec3(.56));
      pixel=vec4(clamp((c-.05)*1.23+.022,0.,1.),1.);
    }`)
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  const location=gl.getUniformLocation(program,'params[0]')
  return {
    draw(stage,pose,time,offset) {
      const [yaw,pitch,zoom,gap,x,y]=pose
      const plot=stage===3
      gl.viewport(0,0,canvas.width,canvas.height)
      gl.uniform1fv(location,[canvas.width,canvas.height,time,yaw+offset.x,
        Math.max(.18,Math.min(1.56,pitch+offset.y)),zoom,gap,
        +(stage===1),+plot,2,x,y,1,pose[6]-Number(stage===1)])
      gl.drawArrays(gl.TRIANGLES,0,3)
    },
    pose:stage=>poses[stage],
    dispose(){gl.deleteProgram(program)}
  }
}
