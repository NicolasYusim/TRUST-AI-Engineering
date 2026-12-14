// The interactive lens and the offline renderer share the same material functions.
import source from '../media/studio/optics.metal?raw'

const fragment = source.slice(source.indexOf('float hash'),source.indexOf('kernel void'))
  .replaceAll('constant float *p','float p[14]')
  .replaceAll('float3','vec3').replaceAll('float2','vec2')
  .replaceAll('saturate','sat').replaceAll('atan2','atan')
  .replace(/\b([ijk])\b(?=\s*[*+\-]\s*(?:\d*\.|t\b|k\b))/g,'float($1)')
  .replaceAll('.02*t*j','.02*t*float(j)').replaceAll('t+i)','t+float(i))')
  .replaceAll('*j*24.', '*float(j)*24.')
  .replaceAll('float(float(i))','float(i)')
  .replaceAll('side','faceSide')

export function lens(canvas){
  const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,preserveDrawingBuffer:true})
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
    float sat(float x){return clamp(x,0.,1.);}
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
    draw(angle,stage){
      gl.uniform1fv(location,[canvas.width,canvas.height,1.3,angle,.53,4.38,.46,
        +(stage===1),+(stage===3),0,stage===1?-.05:0,.014,1,0])
      gl.drawArrays(gl.TRIANGLES,0,3)
    },
    dispose(){ gl.deleteProgram(program) }
  }
}
