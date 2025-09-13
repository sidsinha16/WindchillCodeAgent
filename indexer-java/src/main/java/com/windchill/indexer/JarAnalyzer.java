package com.windchill.indexer;

import org.objectweb.asm.*;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.jar.JarEntry;
import java.util.jar.JarFile;

public class JarAnalyzer {
    public static List<ClassMethodRecord> analyzeJars(List<Path> jars) throws IOException {
        List<ClassMethodRecord> out = new ArrayList<>();
        for (Path jarPath : jars) {
            try (JarFile jar = new JarFile(jarPath.toFile())) {
                Enumeration<JarEntry> entries = jar.entries();
                while (entries.hasMoreElements()) {
                    JarEntry e = entries.nextElement();
                    if (e.getName().endsWith(".class")) {
                        try (InputStream is = jar.getInputStream(e)) {
                            ClassReader cr = new ClassReader(is);
                            cr.accept(new ClassVisitor(Opcodes.ASM9) {
                                String pkg;
                                String className;
                                String superName;
                                String[] interfaces;
                                boolean isPublic;

                                @Override
                                public void visit(int version, int access, String name, String signature, String superName, String[] interfaces) {
                                    this.pkg = name.contains("/") ? name.substring(0, name.lastIndexOf('/')).replace('/', '.') : "";
                                    this.className = name.contains("/") ? name.substring(name.lastIndexOf('/') + 1) : name;
                                    this.superName = superName != null ? superName.replace('/', '.') : null;
                                    if (interfaces != null) {
                                        this.interfaces = Arrays.stream(interfaces).map(s -> s.replace('/', '.')).toArray(String[]::new);
                                    } else this.interfaces = new String[0];
                                    this.isPublic = (access & Opcodes.ACC_PUBLIC) != 0;
                                }

                                @Override
                                public MethodVisitor visitMethod(int access, String name, String descriptor, String signature, String[] exceptions) {
                                    if (!isPublic || (access & Opcodes.ACC_PUBLIC) == 0) return null;
                                    if (name.equals("<init>") || name.equals("<clinit>")) return null;
                                    MethodType mt = MethodType.fromDescriptor(descriptor);
                                    List<Param> params = new ArrayList<>();
                                    for (int i = 0; i < mt.paramTypes.size(); i++) {
                                        params.add(new Param("arg" + i, mt.paramTypes.get(i)));
                                    }
                                    String returnType = mt.returnType;
                                    String signatureStr = returnType + " " + name + "(" + String.join(", ", mt.paramTypes) + ")";
                                    String id = (pkg.isEmpty()?"":pkg+".") + className + "_" + name + "_" + Math.abs(signatureStr.hashCode());
                                    ClassMethodRecord rec = new ClassMethodRecord(pkg, className, name, signatureStr, returnType, params, exceptionsArray(exceptions), superName, this.interfaces, jarPath.getFileName().toString());
                                    out.add(rec);
                                    return null;
                                }
                            }, 0);
                        }
                    }
                }
            }
        }
        return out;
    }

    private static List<String> exceptionsArray(String[] ex) {
        if (ex == null) return Collections.emptyList();
        List<String> l = new ArrayList<>();
        for (String e : ex) l.add(e.replace('/', '.'));
        return l;
    }

    static class MethodType {
        String returnType;
        List<String> paramTypes;
        static MethodType fromDescriptor(String desc) {
            Type t = Type.getMethodType(desc);
            String ret = mapType(t.getReturnType());
            List<String> params = new ArrayList<>();
            for (Type pt : t.getArgumentTypes()) params.add(mapType(pt));
            MethodType mt = new MethodType();
            mt.returnType = ret; mt.paramTypes = params; return mt;
        }
        static String mapType(Type t) {
            switch (t.getSort()) {
                case Type.VOID: return "void";
                case Type.BOOLEAN: return "boolean";
                case Type.CHAR: return "char";
                case Type.BYTE: return "byte";
                case Type.SHORT: return "short";
                case Type.INT: return "int";
                case Type.FLOAT: return "float";
                case Type.LONG: return "long";
                case Type.DOUBLE: return "double";
                case Type.ARRAY: return mapType(t.getElementType()) + "[]";
                case Type.OBJECT: return t.getClassName();
                default: return t.toString();
            }
        }
    }
}