import os
import numpy as np
from PIL import Image

TARGET_COLORS = [
    (76, 115, 160),
    (116, 157, 201),
    (140, 182, 226),
    (226, 226, 92),
    (168, 32, 56),
    (198, 81, 107),
    (211, 110, 124),
]

THRESHOLD = 30
OUTPUT_FILENAME = "extracted_colors.png"

def extract_colors_from_image(image):
    """ Extracts the target colors from a single image and returns a transparent result. """
    data = np.array(image)
    
    r, g, b, a = data[:, :, 0], data[:, :, 1], data[:, :, 2], data[:, :, 3]

    extracted_layer = np.zeros_like(data)
    extracted_layer[:, :, 3] = 0 

    for color in TARGET_COLORS:
        mask = (
            (abs(r - color[0]) <= THRESHOLD) &
            (abs(g - color[1]) <= THRESHOLD) &
            (abs(b - color[2]) <= THRESHOLD)
        )
        extracted_layer[mask] = data[mask]

    return Image.fromarray(extracted_layer, "RGBA")

def process_images(folder_path, output_path):
    """ Processes all .png images in a folder and merges extracted colors into one final image. """
    
    if not os.path.exists(folder_path):
        print("Error: Folder does not exist!")
        return

    images = [f for f in os.listdir(folder_path) if f.endswith(".png")]
    
    if not images:
        print("No PNG files found in the folder.")
        return

    first_image = Image.open(os.path.join(folder_path, images[0])).convert("RGBA")
    width, height = first_image.size
    
    final_output = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    for filename in images:
        img_path = os.path.join(folder_path, filename)
        image = Image.open(img_path).convert("RGBA")

        extracted_layer = extract_colors_from_image(image)
        
        final_output = Image.alpha_composite(final_output, extracted_layer)

    final_output.save(output_path, "PNG")
    print(f"Final extracted colors saved as: {output_path}")

if __name__ == "__main__":
    folder_path = os.path.abspath("/home/kenneth/Desktop/prosjekt/geosint/FrostAPI/log")
    
    if not os.path.exists(folder_path):
        print("Error: Folder does not ")
    else:
        output_path = os.path.join(folder_path, OUTPUT_FILENAME)
        process_images(folder_path, output_path)
