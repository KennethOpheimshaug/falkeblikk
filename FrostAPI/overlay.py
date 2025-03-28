import os
import numpy as np
from PIL import Image

# Define colors to extract
TARGET_COLORS = np.array([
    (76, 115, 160),
    (116, 157, 201),
    (140, 182, 226),
    (226, 226, 92),
    (168, 32, 56),
    (198, 81, 107),
    (211, 110, 124),
])

THRESHOLD =  10 # Adjust for better accuracy
OUTPUT_FILENAME = "extracted_colors.png"  # Name of the final output file

def extract_colors_from_image(image):
    """ Extracts multiple colors using Euclidean distance in RGB space. """
    data = np.array(image)
    r, g, b, a = data[:, :, 0], data[:, :, 1], data[:, :, 2], data[:, :, 3]

    # Stack RGB channels to form a 3D array
    rgb = np.stack([r, g, b], axis=-1)

    # Compute Euclidean distances for all target colors
    masks = np.sqrt(((rgb[:, :, None, :] - TARGET_COLORS) ** 2).sum(axis=-1)) <= THRESHOLD

    # Combine masks to detect all specified colors
    combined_mask = np.any(masks, axis=-1)

    # Create output layer (transparent by default)
    extracted_layer = np.zeros_like(data)
    extracted_layer[:, :, 3] = 0  # Fully transparent background

    # Copy only the selected colors
    extracted_layer[combined_mask] = data[combined_mask]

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

    # Open the first image to determine the output size
    first_image = Image.open(os.path.join(folder_path, images[0])).convert("RGBA")
    width, height = first_image.size
    
    # Create a blank transparent image
    final_output = Image.new("RGBA", (width, height), (0, 0, 0, 0))

    # Process each image and merge results
    for filename in images:
        img_path = os.path.join(folder_path, filename)
        image = Image.open(img_path).convert("RGBA")

        extracted_layer = extract_colors_from_image(image)
        
        # Merge extracted layer into final output
        final_output = Image.alpha_composite(final_output, extracted_layer)

    # Save the final output image
    final_output.save(output_path, "PNG")
    print(f"Final extracted colors saved as: {output_path}")

# Example usage:
if __name__ == "__main__":
    folder_path = os.path.abspath(r"C:\Users\KennethOpheimshaug\Dev\geosint\FrostAPI\log\radar\current")  # Change this to your folder path
    
    if os.path.exists(folder_path):
        output_path = os.path.join(folder_path, OUTPUT_FILENAME)
        process_images(folder_path, output_path)
    else:
        print("Error: Folder does not exist.")
