export const CHARS_PER_LINE = 130;

const MONTH_MAP = {
  january: "JAN", jan: "JAN",
  february: "FEB", feb: "FEB",
  march: "MAR", mar: "MAR",
  april: "APR", apr: "APR",
  may: "MAY",
  june: "JUN", jun: "JUN",
  july: "JUL", jul: "JUL",
  august: "AUG", aug: "AUG",
  september: "SEP", sept: "SEP", sep: "SEP",
  october: "OCT", oct: "OCT",
  november: "NOV", nov: "NOV",
  december: "DEC", dec: "DEC",
};

const MONTH_RE = /\b(january|february|march|april|may|june|july|august|september|october|november|december|sept|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\.?\b/gi;

export function normalizeMonthAbbreviations(value) {
  if (!value || typeof value !== "string") return value || "";
  return value.replace(MONTH_RE, (match, word) => MONTH_MAP[word.toLowerCase()] || match.toUpperCase());
}

export const SAMPLE_CANDIDATE_DATA = {
  first_name: "Aarav",
  second_name: "Verma",
  city_country: "Mumbai, Maharashtra, India",
  linkedin_url: "linkedin.com/in/aarav-verma",
  phone: "+91 98765 43210",
  email: "aarav.verma@email.com",
  summary: "My Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor incididunt ut labore et dolore magna aliqua. Ut enim ad minim veniam, quis nostrud exercitation ullamco laboris nisi ut aliquip ex ea commodo consequat. Duis aute irure dolor in reprehenderit in voluptate velit esse cillum dolore eu fugiat nulla pariatur. Excepteur sint occaecat cupidatat non proident, sunt in culpa qui sunt in culpa qui Phasellus ullamcorper ipsum rutrum nunc. Nunc nonummy metus. Vestibulum volutpat pretium libero, Cras id dui trebur",
  skills: "Integer ante arcu, accumsan a, consectetuer eget, posuere ut, mauris, praesent adipiscing , ahteegnas, ayevo, veniam, quis, nulla pari.",
  edu_1_university: "National Institute of Technology",
  edu_1_city: "Mumbai, India",
  edu_1_program: "B.Tech Computer Science",
  edu_1_gpa: "(GPA – 8.9/10)",
  edu_1_start: "AUG 2020",
  edu_1_end: "MAY 2024",
  edu_1_courses: "Algorithms, Distributed Systems, Databases",
  edu_2_university: "Delhi Public School",
  edu_2_city: "Mumbai, India",
  edu_2_program: "CBSE Class XII",
  edu_2_gpa: "",
  edu_2_start: "JUN 2018",
  edu_2_end: "MAY 2020",
  edu_2_courses: "Physics, Chemistry, Mathematics, Computer Science",
  edu_3_university: "National Public School",
  edu_3_city: "Mumbai, India",
  edu_3_program: "CBSE Class X",
  edu_3_gpa: "",
  edu_3_start: "JUN 2016",
  edu_3_end: "MAY 2018",
  edu_3_courses: "Science, Mathematics, English",
  res_1_title: "Distributed Task Scheduler",
  res_1_org: "IIT Bombay",
  res_1_additional: "Research Internship Project",
  res_1_start: "JAN 2024",
  res_1_end: "APR 2024",
  res_1_b1: "Sed ut perspiciatis unde omnis iste natus error sit voluptatem accusantium doloremque laudantium, totam rem Aenean viverra .",
  res_1_b2: "Neque porro quisquam est, qui dolorem ipsum quia dolor sit amet, consectetur, adipisci velit, sed quia non numquam eius modi tempora incidunt ut labore et dolore magnam aliquam quaerat voluptatem. Ut enim ad pellentesque habitant morbi tristique senectus",
  res_2_title: "Real-Time Code Editor",
  res_2_org: "NIT Mumbai",
  res_2_additional: "Academic Capstone Project",
  res_2_start: "AUG 2023",
  res_2_end: "DEC 2023",
  res_2_b1: "Minim veniam, quis nostrum exercitationem ullam corporis suscipit laboriosam, nisi ut aliquid ex ea commodi consequatur Quis autem vel eum iure reprehenderit qui in ea voluptate velit esse quam nihil molestiae In hac habitasse platea dictumst ramuklihtnes.",
  res_2_b2: "Consequatur, vel illum qui dolorem eum fugiat quo voluptas nulla pariatur At vero eos et accusamus et iusto el praesent libero Sed cursus ante",
  res_3_title: "Cloud Telemetry Engine",
  res_3_org: "NIT Mumbai",
  res_3_additional: "Open Source Contribution",
  res_3_start: "JAN 2023",
  res_3_end: "MAY 2023",
  res_3_b1: "Nulla quis sem at nibh elementum imperdiet. Duis sagittis ipsum. Praesent mauris. Fusce nec tellus sed augue semper porta. Mauris massa. Vestibulum lacinia arcu eget nulla. Class aptent taciti sociosqu ad litora torquent curabitur at lacus ac velit ornare lobortis.",
  res_3_b2: "Per conubia nostra, per inceptos himenaeos. Curabitur sodales ligula in libero. Sed dignissim lacinia nunc. Curabitur tortor ahtews.",
  exp_1_company: "Acme Technologies",
  exp_1_domain: "FinTech",
  exp_1_role: "Software Engineer Intern",
  exp_1_location: "Mumbai, India",
  exp_1_start: "MAY 2023",
  exp_1_end: "JUL 2023",
  exp_1_b1: "Fusce ac turpis quis ligula lacinia aliquet. Mauris ipsum. Nulla metus metus, ullamcorper vel, tincidunt sed, euismod in, nibh.Quisque volutpat condimentum velit. Class aptent taciti sociosqu ad litora torquent per conubia nostra per inceptos himenaeos.",
  exp_1_b2: "Collaborated with product and backend teams to optimize REST API latency and automated integration test coverage.",
  exp_2_company: "Vertex Solutions",
  exp_2_domain: "Cloud SaaS",
  exp_2_role: "Backend Developer Intern",
  exp_2_location: "Bengaluru, India",
  exp_2_start: "DEC 2022",
  exp_2_end: "FEB 2023",
  exp_2_b1: "Proin ut ligula vel nunc egestas porttitor. Morbi lectus risus, iaculis vel, suscipit quis, luctus non, massa. Fusce ac turpis quis ligula lacinia aliquet. Mauris ipsum. Nulla metus metus, ullamcorper vel, tincidunt sed, euismod in, nibh. et malesuada fames ac turpis .",
  exp_2_b2: "Suspendisse potenti. Nunc feugiat mi a tellus consequat imperdiet. Vestibulum sapien. Proin quam. Etiam ultrices. Suspendisse in justo eu magna luctus suscipit. Sed lectus. Integer euismod lacus luctus magna. Quisque cursus, metus vitae pharetra auctor,",
  exp_3_company: "Nova Systems",
  exp_3_domain: "AI & Data",
  exp_3_role: "Research Assistant",
  exp_3_location: "Mumbai, India",
  exp_3_start: "MAY 2022",
  exp_3_end: "JUL 2022",
  exp_3_b1: "In hac habitasse platea dictumst. Curabitur at lacus ac velit ornare lobortis. Curabitur a felis in nunc fringilla tristique. Praesent congue erat at massa. Sed cursus turpis vitae tortor. Vivamus quis mi. Phasellus a est. Phasellus magna quis ligula lacinia aliquet.",
  exp_3_b2: "Evaluated model inference benchmarks and documented reproducible evaluation pipelines for the research team.",
  awards: "Aenean imperdiet. Etiam ultricies nisi vel augue.Curabitur ullamcorper ultricies nisi. Nam eget dui Etiam rhoncus .",
  leadership_1: "Leadership Role, Community/Club Name: Aenean ut eros et nisl sagittis vestibulum. Nullam nulla eros, ultricies sit amet, nonummy id imperdiet feugiat, pede. Pellentesque habitant morbi tristique senectus et netus.",
  leadership_2: "Leadership Role, Community/Club Name: Etiam imperdiet imperdiet orci. Nunc nec neque. Phasellus leo dolor, tempus non, auctor et, hendrerit quis, nisi. Curabitur ligula sapien, tincidunt non, euismod vitae, posuere.",
  achievement: "Maecenas malesuada. Praesent congue erat at massa. Sed cursus turpis vitae tortor. op urallan rahknayhba.",
  community_1: "Role, Community/Club Name: Donec posuere vulputate arcu. Phasellus accumsan cursus velit. Vestibulum fringilla pede sit amet augue. Nullam sagittis. Suspendisse pulvinar, augue ac venenatis condimentum, sem libero.",
  community_2: "Career Counsellor, DAV Group of Schools: Pellentesque velit pede quis nunc. Vestibulum ante ipsum primis in faucibus orci luctus et ultrices posuere cubilia curae; Fusce id purus. Ut varius tincidunt libero.",
  interests: "In dui magna, posuere eget, vestibulum et, tempor auctor, justo, Proin sapien ipsum, porta a, auctor quis, euiql."
};

export const EMPTY_FORM_DATA = Object.keys(SAMPLE_CANDIDATE_DATA).reduce((acc, key) => {
  acc[key] = "";
  return acc;
}, {});

export const LIMITS = {
  personal: {
    first_name: { max_chars: 35, required: true, label: "First Name", placeholder: "<FIRSTNAME>" },
    second_name: { max_chars: 35, required: true, label: "Last Name", placeholder: "<LASTNAME>" },
    city_country: { max_chars: 70, required: true, label: "City, Country", placeholder: "City, State (Or Country If Applying Outside India)" },
    linkedin_url: { max_chars: 60, required: true, label: "LinkedIn URL", placeholder: "LinkedIn" },
    phone: { max_chars: 25, required: true, label: "Phone Number", placeholder: "+91 12233 34455" },
    email: { max_chars: 50, required: true, label: "Email Address", placeholder: "youremail@youremail.com" }
  },
  professional_summary: {
    summary: { max_chars: 560, max_lines: 5, required: true, label: "Professional Summary", placeholder: "Write a concise professional summary..." },
    skills: { max_chars: 180, max_lines: 2, required: true, label: "Skills", placeholder: "Integer ante arcu, accumsan a..." }
  },
  education: {
    num_entries: 3,
    entry_fields: {
      university: { max_chars: 60, required: true, label: "Institution / University Name", placeholder: "ABC University / School Name" },
      city_country: { max_chars: 40, required: true, label: "City, Country", placeholder: "City, Country" },
      program: { max_chars: 60, required: true, label: "Degree / Program", placeholder: "e.g. B.Tech / High School Diploma" },
      gpa: { max_chars: 20, required: false, label: "GPA / Marks / Percentage", placeholder: "(GPA – X.X or XX%)" },
      graduation_date: { max_chars: 30, required: true, label: "Duration (From - To)", placeholder: "e.g. FEB 2022 - MAR 2025" },
      relevant_courses: { max_chars: 80, required: false, label: "Specialization / Major / Stream", placeholder: "e.g. Computer Science, PCM, Commerce" }
    }
  },
  research_projects: {
    num_entries: 3,
    entry_fields: {
      title: { max_chars: 70, required: true, label: "Project/Research Title", placeholder: "Research Paper /Project Name" },
      organization: { max_chars: 50, required: true, label: "University/Organization", placeholder: "ABC University" },
      additional_info: { max_chars: 60, required: false, label: "Additional Information", placeholder: "with additional information (if any)" },
      start_date: { max_chars: 15, required: true, label: "Start Date", placeholder: "Mon YYYY" },
      end_date: { max_chars: 15, required: true, label: "End Date", placeholder: "Mon YYYY" },
      bullet_1: { max_chars: 285, max_lines: 3, required: true, label: "Description 1", placeholder: "First bullet point description..." },
      bullet_2: { max_chars: 285, max_lines: 3, required: true, label: "Description 2", placeholder: "Second bullet point description..." }
    }
  },
  professional_experience: {
    num_entries: 3,
    entries: [
      {
        num_bullets: 2,
        fields: {
          company: { max_chars: 50, required: true, label: "Company Name", placeholder: "XYZ Company" },
          domain: { max_chars: 35, required: true, label: "Domain/Industry", placeholder: "Domain/Industry" },
          role: { max_chars: 35, required: true, label: "Role Name", placeholder: "Role Name" },
          location: { max_chars: 40, required: true, label: "Location", placeholder: "e.g. Mumbai, India or Remote" },
          start_date: { max_chars: 15, required: true, label: "Start Date", placeholder: "Mon YYYY" },
          end_date: { max_chars: 15, required: true, label: "End Date", placeholder: "Mon YYYY" },
          bullet_1: { max_chars: 285, max_lines: 3, required: true, label: "Description 1", placeholder: "First bullet point description..." },
          bullet_2: { max_chars: 285, max_lines: 3, required: true, label: "Description 2", placeholder: "Second bullet point description..." }
        }
      },
      {
        num_bullets: 2,
        fields: {
          company: { max_chars: 50, required: false, label: "Company Name", placeholder: "XYZ Company" },
          domain: { max_chars: 35, required: false, label: "Domain/Industry", placeholder: "Domain/Industry" },
          role: { max_chars: 35, required: false, label: "Role Name", placeholder: "Role Name" },
          location: { max_chars: 40, required: false, label: "Location", placeholder: "e.g. Mumbai, India or Remote" },
          start_date: { max_chars: 15, required: false, label: "Start Date", placeholder: "Mon YYYY" },
          end_date: { max_chars: 15, required: false, label: "End Date", placeholder: "Mon YYYY" },
          bullet_1: { max_chars: 285, max_lines: 3, required: false, label: "Description 1", placeholder: "First bullet point description..." },
          bullet_2: { max_chars: 285, max_lines: 3, required: false, label: "Description 2", placeholder: "Second bullet point description..." }
        }
      },
      {
        num_bullets: 2,
        fields: {
          company: { max_chars: 50, required: false, label: "Company Name", placeholder: "XYZ Company" },
          domain: { max_chars: 35, required: false, label: "Domain/Industry", placeholder: "Domain/Industry" },
          role: { max_chars: 35, required: false, label: "Role Name", placeholder: "Role Name" },
          location: { max_chars: 40, required: false, label: "Location", placeholder: "e.g. Mumbai, India or Remote" },
          start_date: { max_chars: 15, required: false, label: "Start Date", placeholder: "Mon YYYY" },
          end_date: { max_chars: 15, required: false, label: "End Date", placeholder: "Mon YYYY" },
          bullet_1: { max_chars: 285, max_lines: 3, required: false, label: "Description 1", placeholder: "First bullet point description..." },
          bullet_2: { max_chars: 285, max_lines: 3, required: false, label: "Description 2", placeholder: "Second bullet point description..." }
        }
      }
    ]
  },
  achievements_leadership: {
    awards: { max_chars: 180, max_lines: 2, required: false, label: "Awards (if any)", placeholder: "Aenean imperdiet. Etiam ultricies nisi..." },
    leadership_1: { max_chars: 220, max_lines: 3, required: false, label: "Leadership Entry 1", placeholder: "Leadership Role, Community/Club Name: ..." },
    leadership_2: { max_chars: 220, max_lines: 3, required: false, label: "Leadership Entry 2", placeholder: "Leadership Role, Community/Club Name: ..." },
    achievement: { max_chars: 180, max_lines: 2, required: false, label: "Achievement (if any)", placeholder: "Maecenas malesuada..." },
    community_1: { max_chars: 220, max_lines: 3, required: false, label: "Community Entry 1", placeholder: "Role, Community/Club Name: ..." },
    community_2: { max_chars: 220, max_lines: 3, required: false, label: "Community Entry 2", placeholder: "Career Counsellor, DAV Group of Schools: ..." },
    interests: { max_chars: 180, max_lines: 2, required: false, label: "Interests", placeholder: "In dui magna, posuere eget..." }
  }
};

export function estimateLines(text, charsPerLine = CHARS_PER_LINE) {
  if (!text || !text.trim()) return 0;
  let total = 0;
  const paragraphs = text.split('\n');
  for (const p of paragraphs) {
    const trimmed = p.trim();
    if (!trimmed) {
      total += 1;
    } else {
      total += Math.max(1, Math.ceil(trimmed.length / charsPerLine));
    }
  }
  return total;
}

export function toStructuredData(formData) {
  return {
    personal_info: {
      first_name: formData.first_name || "",
      second_name: formData.second_name || "",
      city_country: formData.city_country || "",
      linkedin_url: formData.linkedin_url || "",
      phone: formData.phone || "",
      email: formData.email || "",
    },
    professional_summary: {
      summary: formData.summary || "",
      skills: formData.skills || "",
    },
    education: [1, 2, 3].map(i => {
      const start = normalizeMonthAbbreviations((formData[`edu_${i}_start`] || "").trim());
      const end = normalizeMonthAbbreviations((formData[`edu_${i}_end`] || "").trim());
      const legacyDate = normalizeMonthAbbreviations((formData[`edu_${i}_date`] || "").trim());
      const graduationDate = (start || end) ? [start, end].filter(Boolean).join(" – ") : legacyDate;
      return {
        university: formData[`edu_${i}_university`] || "",
        city_country: formData[`edu_${i}_city`] || "",
        program: formData[`edu_${i}_program`] || "",
        gpa: formData[`edu_${i}_gpa`] || "",
        graduation_date: graduationDate,
        relevant_courses: formData[`edu_${i}_courses`] || "",
      };
    }),
    research_projects: [1, 2, 3].map(i => ({
      title: formData[`res_${i}_title`] || "",
      organization: formData[`res_${i}_org`] || "",
      additional_info: formData[`res_${i}_additional`] || "",
      start_date: normalizeMonthAbbreviations(formData[`res_${i}_start`] || ""),
      end_date: normalizeMonthAbbreviations(formData[`res_${i}_end`] || ""),
      bullet_1: formData[`res_${i}_b1`] || "",
      bullet_2: formData[`res_${i}_b2`] || "",
    })),
    professional_experience: [
      {
        company: formData.exp_1_company || "",
        domain: formData.exp_1_domain || "",
        role: formData.exp_1_role || "",
        location: formData.exp_1_location || "",
        start_date: normalizeMonthAbbreviations(formData.exp_1_start || ""),
        end_date: normalizeMonthAbbreviations(formData.exp_1_end || ""),
        bullets: [formData.exp_1_b1 || "", formData.exp_1_b2 || ""],
      },
      {
        company: formData.exp_2_company || "",
        domain: formData.exp_2_domain || "",
        role: formData.exp_2_role || "",
        location: formData.exp_2_location || "",
        start_date: normalizeMonthAbbreviations(formData.exp_2_start || ""),
        end_date: normalizeMonthAbbreviations(formData.exp_2_end || ""),
        bullets: [formData.exp_2_b1 || "", formData.exp_2_b2 || ""],
      },
      {
        company: formData.exp_3_company || "",
        domain: formData.exp_3_domain || "",
        role: formData.exp_3_role || "",
        location: formData.exp_3_location || "",
        start_date: normalizeMonthAbbreviations(formData.exp_3_start || ""),
        end_date: normalizeMonthAbbreviations(formData.exp_3_end || ""),
        bullets: [formData.exp_3_b1 || "", formData.exp_3_b2 || ""],
      },
    ],
    achievements_leadership: {
      awards: formData.awards || "",
      leadership_1: formData.leadership_1 || "",
      leadership_2: formData.leadership_2 || "",
      achievement: formData.achievement || "",
      community_1: formData.community_1 || "",
      community_2: formData.community_2 || "",
      interests: formData.interests || "",
    },
  };
}

