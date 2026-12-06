const settings = {
    colors: {
        strand5Prime: "#343638",
        strand3Prime: "#626569",
        rungs: "#bfc2c5",
        bases: {
            A: "#343638",
            T: "#626569",
            G: "#93979a",
            C: "#bfc2c5"
        }
    },

        // Amino acid sequence: SNPSEARCH
        // the generator I used was from https://www.cusabio.com/Protein-to-DNA-Sequence-Generator.html
    sequences: {
        strand5Prime: "ATGTCTAATCCTTCTGAAGCTCGTTGTCATTAA",
        strand3Prime: "TACAGATTAGGAAGACTTCGAGCAACAGTAATT"
    }
};

const canvas = document.getElementById("dna");
const context = canvas.getContext("2d");
const loading = document.getElementById("loading");
const length = settings.sequences.strand5Prime.length;

let animation;

function wave(x, time, phase = 0) {
    return canvas.height / 2
        + 25 * Math.sin(x * 0.035 - time * 0.004 + phase);
}

function baseX(index) {
    return 8 + index * (canvas.width - 16) / (length - 1);
}

function draw(time) {
    context.clearRect(0, 0, canvas.width, canvas.height);

    drawRungs(time);
    drawStrand(time, 0, settings.colors.strand5Prime);
    drawStrand(time, Math.PI, settings.colors.strand3Prime);
    drawBases(time);

    animation = requestAnimationFrame(draw);
}

function drawRungs(time) {
    context.beginPath();

    for (let i = 0; i < length; i++) {
        const x = baseX(i);

        context.moveTo(x, wave(x, time));
        context.lineTo(x, wave(x, time, Math.PI));
    }

    context.strokeStyle = settings.colors.rungs;
    context.lineWidth = 1.5;
    context.stroke();
}

function drawStrand(time, phase, color) {
    context.beginPath();
    context.moveTo(0, wave(0, time, phase));

    for (let x = 1; x <= canvas.width; x++) {
        context.lineTo(x, wave(x, time, phase));
    }

    context.strokeStyle = color;
    context.lineWidth = 2;
    context.stroke();
}

function drawBases(time) {
    const strands = [
        { phase: 0, sequence: settings.sequences.strand5Prime },
        { phase: Math.PI, sequence: settings.sequences.strand3Prime }
    ];

    for (const strand of strands) {
        for (let i = 0; i < length; i++) {
            const x = baseX(i);
            const y = wave(x, time, strand.phase);

            context.beginPath();
            context.arc(x, y, 3.3, 0, Math.PI * 2);
            context.fillStyle = settings.colors.bases[strand.sequence[i]];
            context.fill();
        }
    }
}

// Start the animation when a search is submitted
document.querySelectorAll("form").forEach(form => {
    form.addEventListener("submit", () => {
        loading.hidden = false;
        cancelAnimationFrame(animation);
        animation = requestAnimationFrame(draw);
    });
});

// Hide the animation when the page is loaded or restored
window.addEventListener("pageshow", () => {
    loading.hidden = true;
    cancelAnimationFrame(animation);
});