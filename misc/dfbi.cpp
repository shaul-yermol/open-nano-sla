#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <linux/fb.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <unistd.h>

// Compile with g++ -std=c++17 -Wall -Wextra -pedantic -o /tmp/dfbi /home/shaul/projects/open-nano-sla/remote/open-nano-dlp/dfbi/dfbi.cpp

static uint32_t pack_channel(uint8_t value, const fb_bitfield& field)
{
    if (field.length == 0)
        return 0;

    const uint32_t maximum = (1u << field.length) - 1u;
    return ((static_cast<uint32_t>(value) * maximum) / 255u) << field.offset;
}

static uint32_t pack_pixel(uint8_t red, uint8_t green, uint8_t blue,
                           const fb_var_screeninfo& info)
{
    return pack_channel(red, info.red) |
           pack_channel(green, info.green) |
           pack_channel(blue, info.blue);
}

int main(int argc, char* argv[])
{
    const char* device = argc > 1 ? argv[1] : "/dev/fb0";
    const int framebuffer = open(device, O_RDWR);
    if (framebuffer < 0) {
        std::cerr << "Cannot open " << device << ": " << std::strerror(errno)
                  << '\n';
        return 1;
    }

    fb_var_screeninfo variable_info{};
    fb_fix_screeninfo fixed_info{};
    if (ioctl(framebuffer, FBIOGET_VSCREENINFO, &variable_info) < 0 ||
        ioctl(framebuffer, FBIOGET_FSCREENINFO, &fixed_info) < 0) {
        std::cerr << "Cannot read framebuffer information: "
                  << std::strerror(errno) << '\n';
        close(framebuffer);
        return 1;
    }

    // print all variable_info fields for debugging:
    std::cout << "fixed_info: " << std::endl;
    std::cout << "  id: " << fixed_info.id << std::endl;
    std::cout << "  smem_start: " << fixed_info.smem_start << std::endl;
    std::cout << "  smem_len: " << fixed_info.smem_len << std::endl;
    std::cout << "  type: " << fixed_info.type << std::endl;
    std::cout << "  type_aux: " << fixed_info.type_aux << std::endl;
    std::cout << "  visual: " << fixed_info.visual << std::endl;
    std::cout << "  xpanstep: " << fixed_info.xpanstep << std::endl;
    std::cout << "  ypanstep: " << fixed_info.ypanstep << std::endl;
    std::cout << "  ywrapstep: " << fixed_info.ywrapstep << std::endl;
    std::cout << "  line_length: " << fixed_info.line_length << std::endl;
    std::cout << "  mmio_start: " << fixed_info.mmio_start << std::endl;
    std::cout << "  mmio_len: " << fixed_info.mmio_len << std::endl;
    std::cout << "  accel: " << fixed_info.accel << std::endl;
    std::cout << "  capabilities: " << fixed_info.capabilities << std::endl;
    std::cout << "  reserved: " << fixed_info.reserved[0] << ", " << fixed_info.reserved[1] << std::endl;

    std::cout << "variable_info: " << std::endl;

	// /* Timing: All values in pixclocks, except pixclock (of course) */
	// __u32 pixclock;			/* pixel clock in ps (pico seconds) */
	// __u32 left_margin;		/* time from sync to picture	*/
	// __u32 right_margin;		/* time from picture to sync	*/
	// __u32 upper_margin;		/* time from sync to picture	*/
	// __u32 lower_margin;
	// __u32 hsync_len;		/* length of horizontal sync	*/
	// __u32 vsync_len;		/* length of vertical sync	*/
	// __u32 sync;			/* see FB_SYNC_*		*/
	// __u32 vmode;			/* see FB_VMODE_*		*/
	// __u32 rotate;			/* angle we rotate counter clockwise */
	// __u32 colorspace;		/* colorspace for FOURCC-based modes */
	// __u32 reserved[4];		/* Reserved for future compatibility */
    std::cout << "  width: " << variable_info.xres << ", height: " << variable_info.yres << ", bits per pixel: " << variable_info.bits_per_pixel << '\n';
    std::cout << "  line length: " << variable_info.xres_virtual << " bytes\n";
    std::cout << "  virtual width: " << variable_info.xres_virtual << ", virtual height: " << variable_info.yres_virtual << '\n';
    std::cout << "  offset x: " << variable_info.xoffset << ", offset y: " << variable_info.yoffset << '\n';
    std::cout << "  non-standard format: " << variable_info.nonstd << '\n';
    std::cout << "  activation: " << variable_info.activate << '\n';
    std::cout << "  physical height: " << variable_info.height << " mm, width: " << variable_info.width << " mm\n";
    std::cout << "  acceleration flags: " << variable_info.accel_flags << '\n';
    std::cout << "  grayscale: " << variable_info.grayscale << '\n';
    std::cout << "  red bitfield: offset " << variable_info.red.offset << ", length " << variable_info.red.length << ", msb_right " << variable_info.red.msb_right << '\n';
    std::cout << "  green bitfield: offset " << variable_info.green.offset << ", length " << variable_info.green.length << ", msb_right " << variable_info.green.msb_right << '\n';
    std::cout << "  blue bitfield: offset " << variable_info.blue.offset << ", length " << variable_info.blue.length << ", msb_right " << variable_info.blue.msb_right << '\n';
    std::cout << "  transparency bitfield: offset " << variable_info.transp.offset << ", length " << variable_info.transp.length << ", msb_right " << variable_info.transp.msb_right << '\n';
    std::cout << "  pixclock: " << variable_info.pixclock << '\n';
    std::cout << "  left margin: " << variable_info.left_margin << ", right margin: " << variable_info.right_margin << '\n';
    std::cout << "  upper margin: " << variable_info.upper_margin << ", lower margin: " << variable_info.lower_margin << '\n';
    std::cout << "  hsync length: " << variable_info.hsync_len << ", vsync length: " << variable_info.vsync_len << '\n';
    std::cout << "  sync: " << variable_info.sync << '\n';
    std::cout << "  vmode: " << variable_info.vmode << '\n';
    std::cout << "  rotate: " << variable_info.rotate << '\n';
    std::cout << "  colorspace: " << variable_info.colorspace << '\n';
    std::cout << "  reserved: " << variable_info.reserved[0] << ", " << variable_info.reserved[1] << ", " << variable_info.reserved[2] << ", " << variable_info.reserved[3] << '\n';
    
    const size_t mapped_size = static_cast<size_t>(fixed_info.smem_len);
    auto* memory = static_cast<uint8_t*>(mmap(
        nullptr, mapped_size, PROT_READ | PROT_WRITE, MAP_SHARED, framebuffer, 0));
    if (memory == MAP_FAILED) {
        std::cerr << "Cannot map framebuffer: " << std::strerror(errno) << '\n';
        close(framebuffer);
        return 1;
    }

    const unsigned bytes_per_pixel = variable_info.bits_per_pixel / 8;
    if (bytes_per_pixel != 2 && bytes_per_pixel != 3 && bytes_per_pixel != 4) {
        std::cerr << "Unsupported framebuffer depth: "
                  << variable_info.bits_per_pixel << " bits\n";
        munmap(memory, mapped_size);
        close(framebuffer);
        return 1;
    }

    const unsigned width = variable_info.xres;
    const unsigned height = variable_info.yres;
    const unsigned bar_width = std::max(1u, width / 6);

    for (unsigned y = 0; y < height; ++y) {
        for (unsigned x = 0; x < width; ++x) {
            static constexpr uint8_t colors[][3] = {
                {255, 0, 0}, {255, 128, 0}, {255, 255, 0},
                {0, 200, 0}, {0, 100, 255}, {180, 0, 255},
            };
            const unsigned bar = std::min(5u, x / bar_width);
            const bool checker = ((x / 32) + (y / 32)) % 2 == 0;
            const uint8_t shade = checker ? 255 : 150;
            const uint32_t pixel = pack_pixel(
                colors[bar][0] * shade / 255,
                colors[bar][1] * shade / 255,
                colors[bar][2] * shade / 255,
                variable_info);
            const size_t offset = static_cast<size_t>(y) * fixed_info.line_length +
                                  static_cast<size_t>(x) * bytes_per_pixel;
            if (offset + bytes_per_pixel > mapped_size)
                continue;
            std::memcpy(memory + offset, &pixel, bytes_per_pixel);
        }
    }

    // wait for ^C or termination signal to exit before unmapping and closing framebuffer
    std::cout << "Press Ctrl+C to exit...\n";
    pause();

    munmap(memory, mapped_size);
    close(framebuffer);
    return 0;
}