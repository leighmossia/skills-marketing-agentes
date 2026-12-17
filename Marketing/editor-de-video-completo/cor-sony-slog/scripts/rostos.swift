// Detecta rostos com o framework Vision do macOS. Uso: swift rostos.swift imagem.png
// Imprime uma linha por rosto: x0 x1 y0 y1 (frações do quadro, origem no canto superior esquerdo).
import Foundation
import Vision
import AppKit

guard CommandLine.arguments.count > 1,
      let img = NSImage(contentsOfFile: CommandLine.arguments[1]),
      let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { exit(1) }
let req = VNDetectFaceRectanglesRequest()
try? VNImageRequestHandler(cgImage: cg, options: [:]).perform([req])
for f in (req.results ?? []) {
    let b = f.boundingBox
    print(String(format: "%.4f %.4f %.4f %.4f", b.minX, b.maxX, 1 - b.maxY, 1 - b.minY))
}
